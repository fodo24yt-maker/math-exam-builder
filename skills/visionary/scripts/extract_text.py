#!/usr/bin/env python3
"""Cheap, cached reading of course PDFs for visionary.

Reading every PDF as page images eats the context window: one 175-page set of
course notes costs more than all the past exams together. This script turns
each PDF into normalized text ONCE, writes an inventory so you can decide what
to read before opening anything, and prints only the parts you ask for.

Needs `pdftotext` and `pdfinfo` (poppler-utils). Standard library otherwise.

Commands
  inventory  <file|dir>... --out OUT   text cache in OUT/_text/ + OUT/inventory.csv
  outline    <file> [--pages A-B]      table of contents, numbered statements
                                       (Teorema, Definición, ...), proofs and
                                       Importante/Extra boxes, with PDF page numbers
  pages      <file> A-B [--statements-only] [--grep REGEX]
                                       print those pages (or only matching lines)

`<file>` may be the PDF or its cached .txt. Page numbers are always PDF pages
(1-based), which is what the Read tool's `pages` parameter expects too.
"""
import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import unicodedata

PAGE_MARK = "\f"
LOW_TEXT_CHARS = 120          # fewer characters than this on a page -> probably a scan or a figure
BAD_GLYPH_RATIO = 0.02        # share of U+FFFD / private-use glyphs above which formulas are unreadable
NOTES_MIN_PAGES = 30
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif", ".tif", ".tiff"}


# --------------------------------------------------------------------------- text

def normalize(text):
    """pdftotext writes accents as base + combining mark and í as dotless-i + mark."""
    text = text.replace("ı́", "í").replace("ı", "i")
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\ufffd=", "≠")  # the not-equal sign is lost as U+FFFD followed by "="
    return text.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff")


def need_poppler():
    if not shutil.which("pdftotext"):
        sys.exit("ERROR: pdftotext not found. Install poppler-utils "
                 "(Debian/Ubuntu/WSL: sudo apt install poppler-utils; macOS: brew install poppler). "
                 "Without it, read PDFs with the Read tool, a few pages at a time.")


def pdf_to_pages(path):
    need_poppler()
    out = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    pages = normalize(out).split(PAGE_MARK)
    if pages and not pages[-1].strip():
        pages.pop()
    return pages


def cache_path(out_dir, src):
    stem = os.path.splitext(os.path.basename(src))[0]
    return os.path.join(out_dir, "_text", stem + ".txt")


def load_pages(path):
    """Accept a PDF or a cached .txt (pages separated by form feeds)."""
    if path.lower().endswith(".pdf"):
        return pdf_to_pages(path)
    with open(path, encoding="utf-8") as fh:
        pages = fh.read().split(PAGE_MARK)
    if pages and not pages[-1].strip():
        pages.pop()
    return pages


def bad_glyph_ratio(page):
    if not page:
        return 0.0
    bad = sum(1 for ch in page if ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF)
    return bad / max(1, len(page.strip()))


# --------------------------------------------------------------------------- guessing

KIND_PATTERNS = [
    ("practice", r"\bpr[aá]ctico\s*\d+|\bhoja de ejercicios|\bproblem set|\brepartido\s*\d+"),
    ("past_exam", r"\bparcial\b|\bexamen\b|\bprueba\b|\brecuperatorio\b|\bmidterm\b|\bfinal exam\b|\bquiz\b"),
    ("syllabus", r"\bprograma (del curso|de la asignatura)\b|\bsyllabus\b|\bcronograma\b"),
    ("notes", r"\bnotas de (curso|clase)\b|\bapuntes\b|\bteórico\b|\blecture notes\b"),
]
SOLUTION_RE = re.compile(r"^\s*(soluci[oó]n|resoluci[oó]n|solution)\b|^\s*respuesta\s*:", re.I | re.M)
YEAR_RE = re.compile(r"(?<!\d)(19[89]\d|20[0-4]\d)(?!\d)")
TERM_RE = [
    ("S1", re.compile(r"primer\s+semestre|1er\.?\s*sem|\bi\s+semestre|\b(marzo|abril|mayo|junio|julio)\b", re.I)),
    ("S2", re.compile(r"segundo\s+semestre|2do\.?\s*sem|\bii\s+semestre|\b(agosto|setiembre|septiembre|octubre|noviembre|diciembre)\b", re.I)),
]
EVAL_RE = [
    ("P1", re.compile(r"primer\s+parcial|1er\.?\s*parcial|parcial\s*1\b|\bp1\b", re.I)),
    ("P2", re.compile(r"segundo\s+parcial|2do\.?\s*parcial|parcial\s*2\b|\bp2\b", re.I)),
    ("final", re.compile(r"\bexamen\b(?!\s+parcial)|\bfinal\b", re.I)),
    ("recup", re.compile(r"recuperatorio|revancha", re.I)),
]
DATE_RE = re.compile(r"\b(\d{1,2})\s+de\s+([a-záé]+)\s+(?:de\s+)?(\d{4})", re.I)
MONTHS = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto setiembre octubre noviembre diciembre".split())}
MONTHS["septiembre"] = 9


def guess(fname, pages):
    head = "\n".join(pages[:2])
    lowname = fname.lower()
    kind = ""
    for k, pat in KIND_PATTERNS:
        if re.search(pat, head, re.I) or re.search(pat, lowname.replace("_", " "), re.I):
            kind = k
            break
    if len(pages) >= NOTES_MIN_PAGES and kind in ("", "notes", "past_exam"):
        kind = "notes"
    if not kind:
        kind = "unknown"
    has_solutions = bool(SOLUTION_RE.search("\n".join(pages))) or bool(re.search(r"sol(ucion|ution)?\b", lowname))
    first = "\n".join(pages[:1])
    years = YEAR_RE.findall(first) or YEAR_RE.findall(fname)
    year = max(years) if years else ""
    term = next((t for t, rx in TERM_RE if rx.search(first)), "")
    evaluation = next((e for e, rx in EVAL_RE if rx.search(first) or rx.search(lowname.replace("_", " "))), "")
    date = ""
    m = DATE_RE.search(first)
    if m and m.group(2).lower() in MONTHS:
        date = f"{m.group(3)}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    title = " | ".join(l.strip() for l in first.splitlines() if l.strip())[:160]
    return kind, has_solutions, year, term, evaluation, date, title


# --------------------------------------------------------------------------- inventory

def collect(inputs):
    files = []
    for p in inputs:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                # don't descend into our own caches below the folder we were given
                dirs[:] = sorted(d for d in dirs if d not in ("_text", "_runs") and not d.startswith("."))
                files += [os.path.join(root, n) for n in sorted(names)]
        else:
            files.append(p)
    keep = []
    for f in files:
        if ":Zone.Identifier" in f or os.path.basename(f).startswith("."):
            continue                      # Windows download metadata, hidden files
        ext = os.path.splitext(f)[1].lower()
        if ext == ".pdf" or ext in IMAGE_EXT:
            keep.append(f)
    return keep


def cmd_inventory(args):
    files = collect(args.inputs)
    if not files:
        sys.exit("ERROR: no PDF or image files found")
    os.makedirs(os.path.join(args.out, "_text"), exist_ok=True)
    rows, seen = [], {}
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        with open(f, "rb") as fh:
            digest = hashlib.sha1(fh.read()).hexdigest()[:12]
        dup_of = seen.get(digest, "")
        seen.setdefault(digest, os.path.basename(f))
        if ext in IMAGE_EXT:
            rows.append(dict(file=f, kind="image", pages=1, chars=0, has_solutions="", year="", term="",
                             evaluation="", date="", needs_image="all", sha1=digest, dup_of=dup_of,
                             text="", title=""))
            continue
        pages = pdf_to_pages(f)
        txt = cache_path(args.out, f)
        with open(txt, "w", encoding="utf-8") as fh:
            fh.write(PAGE_MARK.join(pages) + PAGE_MARK)
        low = [str(i + 1) for i, p in enumerate(pages)
               if len(p.strip()) < LOW_TEXT_CHARS or bad_glyph_ratio(p) > BAD_GLYPH_RATIO]
        kind, sol, year, term, ev, date, title = guess(os.path.basename(f), pages)
        rows.append(dict(file=f, kind=kind, pages=len(pages), chars=sum(len(p) for p in pages),
                         has_solutions="yes" if sol else "no", year=year, term=term, evaluation=ev,
                         date=date, needs_image=compress(low), sha1=digest, dup_of=dup_of,
                         text=txt, title=title))
    # Same statement under two names (e.g. version1.pdf / Version01.pdf) with different bytes:
    by_head = {}
    for r in rows:
        if r["kind"] == "past_exam" and r["text"]:
            head = re.sub(r"\s+", " ", load_pages(r["text"])[0])[:600]
            key = hashlib.sha1(head.encode()).hexdigest()
            if key in by_head and not r["dup_of"]:
                r["dup_of"] = os.path.basename(by_head[key]) + " (same first page)"
            by_head.setdefault(key, r["file"])
    cols = ["file", "kind", "pages", "chars", "has_solutions", "year", "term", "evaluation", "date",
            "needs_image", "dup_of", "sha1", "text", "title"]
    inv = os.path.join(args.out, "inventory.csv")
    with open(inv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    total_tokens = sum(r["chars"] for r in rows) // 3
    print(f"Wrote {inv} and {len(rows)} text files in {os.path.join(args.out, '_text')}/ "
          f"(~{total_tokens:,} tokens if read in full; read selectively)")
    print(f"{'kind':10} {'pages':>5} {'~tok':>7} {'yr':4} {'term':4} {'eval':5} {'sol':3}  file")
    for r in sorted(rows, key=lambda r: (r["kind"], r["year"], r["term"], r["file"])):
        note = f"  DUP of {r['dup_of']}" if r["dup_of"] else ""
        if r["needs_image"]:
            note += f"  image pages: {r['needs_image']}"
        print(f"{r['kind']:10} {r['pages']:>5} {r['chars'] // 3:>7} {r['year']:4} {r['term']:4} "
              f"{r['evaluation']:5} {r['has_solutions'][:3]:3}  {os.path.basename(r['file'])}{note}")
    print("Kinds and dates are GUESSES from the first page and the file name: confirm them as you read.")


def compress(nums):
    """['1','2','3','7'] -> '1-3,7'"""
    if not nums:
        return ""
    n = [int(x) for x in nums]
    out, start, prev = [], n[0], n[0]
    for x in n[1:] + [None]:
        if x is not None and x == prev + 1:
            prev = x
            continue
        out.append(f"{start}-{prev}" if start != prev else f"{start}")
        if x is not None:
            start = prev = x
    return ",".join(out)


# --------------------------------------------------------------------------- outline

TOC_LINE = re.compile(r"^\s*(\d+(?:\.\d+){0,2})\.?\s+(\S.*?)\s*(?:\.\s*){2,}\s*(\d+)\s*$|"
                      r"^\s*(\d+(?:\.\d+){0,2})\.\s+(\S.*?\S)\s{3,}(\d+)\s*$")
STATEMENT = re.compile(r"^\s*(Teorema|Definici[oó]n|Proposici[oó]n|Lema|Corolario|Theorem|Definition|"
                       r"Proposition|Lemma|Corollary)\s+(\d+(?:\.\d+)*)(?:\.(?!\d)|\s*\()")
PROOF = re.compile(r"^\s*(Demostraci[oó]n|Prueba|Proof)\b", re.I)
BOX = re.compile(r"^\s*(Importante|Extra)\s*$|^\s*(Importante|Extra)\s{3,}(Importante|Extra)?", re.I)
CHAPTER = re.compile(r"^\s*(Cap[ií]tulo|Chapter|Unidad)\s+(\d+)\s*$", re.I)


def parse_range(spec, n):
    if not spec:
        return 1, n
    a, _, b = spec.partition("-")
    a = int(a)
    b = int(b) if b else a
    return max(1, a), min(n, b)


OUTLINE_TOC_ONLY_PAGES = 60     # longer documents print only the TOC unless --pages is given
PROOF_END = re.compile(r"^\s*(Observaci[oó]n|Ejemplo|Ejercicio|Nota|Comentario|Remark|Example|Exercise)\b"
                       r"|^\s*\d+\.\d+(\.\d+)*\.?\s+[A-ZÁÉÍÓÚ]")
PROOF_MAX = 120                 # beyond this the end was probably not detected
RUNNING_HEAD = re.compile(r"^\s*(\d{1,4}\s{3,}\S.*|\S.*\s{3,}\d{1,4})\s*$")   # "12   CAPÍTULO 1" headers


def cmd_outline(args):
    pages = load_pages(args.file)
    a, b = parse_range(args.pages, len(pages))
    toc_only = not args.pages and len(pages) > OUTLINE_TOC_ONLY_PAGES
    toc, events = [], []
    proof = None                     # [event index, body lines] of the proof being measured

    def close_proof():
        nonlocal proof
        if proof is not None:
            k, n = proof
            page, text = events[k]
            size = f"~{n} lines" if n <= PROOF_MAX else f"{PROOF_MAX}+ lines?"
            events[k] = (page, text.replace("[proof]", f"[proof {size}]"))
            proof = None

    for i in range(a - 1, b):
        lines = pages[i].splitlines()
        for j, line in enumerate(lines):
            m = TOC_LINE.match(line)
            if m and in_toc(pages, i):
                num = m.group(1) or m.group(4)
                title = (m.group(2) or m.group(5)).strip(" .")
                printed = m.group(3) or m.group(6)
                toc.append((num, title, printed))
                continue
            if toc_only:
                continue
            m = CHAPTER.match(line)
            if m:
                close_proof()
                nxt = next((l.strip() for l in lines[j + 1:] if l.strip()), "")
                events.append((i + 1, f"== {m.group(1)} {m.group(2)}: {nxt[:70]}"))
                continue
            m = STATEMENT.match(line)
            if m:
                close_proof()
                events.append((i + 1, f"   {line.strip()[:95]}"))
                continue
            if PROOF.match(line):
                close_proof()
                if events and events[-1][1].startswith("   ") and "[proof" not in events[-1][1]:
                    events[-1] = (events[-1][0], events[-1][1] + "  [proof]")
                else:
                    events.append((i + 1, "      [proof]"))
                proof = [len(events) - 1, 0]
                continue
            m = BOX.match(line)
            if m:
                events.append((i + 1, f"   <box: {line.strip()[:60]}>"))
                continue
            if proof is not None and PROOF_END.match(line):
                close_proof()
                continue
            if proof is not None and line.strip() and not RUNNING_HEAD.match(line) \
                    and (j not in (0, len(lines) - 1)):
                proof[1] += 1
                if re.search(r"[□■∎]\s*$", line):
                    close_proof()
    close_proof()
    offset = printed_offset(pages)
    if toc:
        print(f"TABLE OF CONTENTS (printed page -> PDF page = printed + {offset})")
        for num, title, printed in toc:
            print(f"  {num:7} {title[:70]:70} p.{printed} -> pdf {int(printed) + offset}")
    if toc_only:
        print(f"{len(pages)} pages: table of contents only. Pick the chapters of the evaluation's "
              f"units and run: extract_text.py outline {args.file} --pages A-B")
        return
    print(f"STATEMENTS AND PROOFS (PDF pages {a}-{b}; proof length in text lines, a rough "
          "measure for comparing proofs, figures and display formulas inflate it)")
    for page, text in events:
        print(f"  p{page:<4}{text}")
    n_st = sum(1 for _, t in events if t.startswith("   ") and not t.startswith("   <"))
    n_pf = sum(1 for _, t in events if "[proof" in t)
    print(f"{n_st} statements, {n_pf} with a proof in the text. Read pages with: "
          f"extract_text.py pages {args.file} A-B")


def in_toc(pages, i):
    """A page belongs to the table of contents if it, or the page before, has the index heading,
    and it comes before the first chapter opening."""
    head = re.compile(r"^\s*([ÍI]ndice|Contents|Table of contents)\b", re.I | re.M)
    if i > 15:
        return False
    if not any(head.search(pages[k]) for k in range(max(0, i - 2), i + 1)):
        return False
    return not any(CHAPTER.search(l) for k in range(0, i + 1) for l in pages[k].splitlines())


def printed_offset(pages):
    """Most common (pdf page - printed page number) from running heads/feet."""
    votes = {}
    for i, p in enumerate(pages):
        lines = [l.strip() for l in p.splitlines() if l.strip()]
        for cand in (lines[:1] + lines[-1:]):
            m = re.match(r"^(\d{1,4})\b|.*\s(\d{1,4})$", cand)
            if m:
                n = int(m.group(1) or m.group(2))
                if 0 < n <= len(pages) + 50:
                    votes[(i + 1) - n] = votes.get((i + 1) - n, 0) + 1
    return max(votes, key=votes.get) if votes else 0


# --------------------------------------------------------------------------- pages

SECTION_START = re.compile(r"^\s*(ejercicio|problema|pregunta|parte\b|verdadero o falso|m[uú]ltiple opci[oó]n|"
                           r"\(?[ivx]+\)\s|\d+\.\s|\d+\)\s|exercise|question|problem)", re.I)
SOLUTION_START = re.compile(r"^\s*(soluci[oó]n|resoluci[oó]n|solution)\b", re.I)
ANSWER_LINE = re.compile(r"^\s*respuesta\s*:", re.I)


def strip_solutions(text):
    out, skipping = [], False
    for line in text.splitlines():
        if SOLUTION_START.match(line):
            skipping = True
            out.append("   [solution omitted]")
            continue
        if skipping and SECTION_START.match(line):
            skipping = False
        if ANSWER_LINE.match(line):
            continue
        if not skipping:
            out.append(line)
    return "\n".join(out)


def cmd_pages(args):
    pages = load_pages(args.file)
    a, b = parse_range(args.range, len(pages))
    rx = re.compile(args.grep, re.I) if args.grep else None
    for i in range(a - 1, b):
        text = pages[i]
        if args.statements_only:
            text = strip_solutions(text)
        lines = [l.rstrip() for l in text.splitlines()]
        if rx:
            shown = set()
            for j, l in enumerate(lines):
                if rx.search(l):
                    for k in range(j, min(len(lines), j + 1 + args.context)):
                        if k not in shown and lines[k].strip():
                            shown.add(k)
                            print(f"p{i + 1}: {lines[k].strip()}")
            continue
        lines = squeeze(lines)
        print(f"=== page {i + 1} ===")
        print("\n".join(lines))


def squeeze(lines):
    """Drop blank runs and strip the left margin pdftotext adds for centered text."""
    out, blank = [], False
    for l in lines:
        if not l.strip():
            if not blank:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(re.sub(r"^ {12,}", "      ", l))
    return out


# --------------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inventory")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_inventory)
    p = sub.add_parser("outline")
    p.add_argument("file")
    p.add_argument("--pages")
    p.set_defaults(fn=cmd_outline)
    p = sub.add_parser("pages")
    p.add_argument("file")
    p.add_argument("range")
    p.add_argument("--statements-only", action="store_true",
                   help="drop 'Solución:' blocks and 'Respuesta:' lines (for solved exams). "
                        "Heuristic: a statement line inside a solution block can be lost; check "
                        "the item count against the exam header and reread that page in full "
                        "if they differ")
    p.add_argument("--grep")
    p.add_argument("--context", type=int, default=0, help="with --grep: also print N lines after each match")
    p.set_defaults(fn=cmd_pages)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
