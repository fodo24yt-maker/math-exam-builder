#!/usr/bin/env python3
"""Set up a study folder for math-exam-builder and check what is installed.

Usage (from the student's study folder):
    python3 <skill-dir>/scripts/setup_check.py [--folder PATH] [--no-create]

Creates data/ and output/ with their subfolders if missing, writes a short guide in data/,
then prints what was found: tools (Python, pdftotext, Node.js, a Chromium browser) and the
material already in data/. Standard library only; it never installs anything.
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import sys

FOLDERS = {
    "data/past-exams": "past exams of this course (the most valuable input), solved or not",
    "data/reference": "the most recent exam, or one you know the real exam will look like",
    "data/notes": "class notes, theory, books, slides, practice sheets (prácticos)",
    "data/syllabus": "the course program / list of units",
    "output/analysis": "",
    "output/plans": "",
    "output/exams": "",
}

GUIDE = """Put your study material here. If you are not sure where a file goes, put it
anywhere inside data/: the plugin looks at every file and works out what it is.

  past-exams/  past exams of this course, solved or not (the most valuable input)
  reference/   the most recent exam, or one you know the real exam will look like
  notes/       class notes, theory, books, slides, practice sheets (prácticos)
  syllabus/    the course program or list of units

PDFs, photos (jpg/png) and text files all work. Then go back to Claude and say, for
example: "Tengo el segundo parcial de <curso> el <fecha>. ¿Qué es lo más probable que salga?"

---

Poné acá tu material. Si no sabés en qué carpeta va un archivo, ponelo en cualquier
lugar dentro de data/: el plugin mira cada archivo y se da cuenta de qué es.

  past-exams/  parciales y exámenes anteriores del curso (lo más valioso), con o sin solución
  reference/   el último parcial, o uno al que sepas que se va a parecer el real
  notes/       apuntes, teórico, libros, diapositivas, prácticos
  syllabus/    el programa del curso o la lista de temas
"""

MATERIAL_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".md", ".docx", ".tex", ".webp", ".heic"}


def browser_found():
    env = os.environ.get("BROWSER_PATH")
    if env and os.path.exists(env):
        return env
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "msedge", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    home = os.path.expanduser("~")
    cands = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/snap/bin/chromium",
    ]
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("LOCALAPPDATA", "")):
        if base:
            cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                      os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    pw = os.path.join(home, ".cache", "ms-playwright")
    if os.path.isdir(pw):
        for d in sorted(os.listdir(pw), reverse=True):
            cands += [os.path.join(pw, d, "chrome-headless-shell-linux64", "chrome-headless-shell"),
                      os.path.join(pw, d, "chrome-linux64", "chrome")]
    return next((c for c in cands if os.path.exists(c)), "")


def install_hint(tool):
    system = platform.system()
    hints = {
        "pdftotext": {
            "Linux": "sudo apt install poppler-utils   (Fedora: sudo dnf install poppler-utils)",
            "Darwin": "brew install poppler",
            "Windows": "winget install oschwartz10612.Poppler  (or download Poppler for Windows "
                       "and add its bin folder to PATH)",
        },
        "node": {
            "Linux": "install Node.js LTS from https://nodejs.org (or: sudo apt install nodejs)",
            "Darwin": "brew install node   (or the installer from https://nodejs.org)",
            "Windows": "winget install OpenJS.NodeJS.LTS   (or the installer from https://nodejs.org)",
        },
        "browser": {
            "Linux": "install Google Chrome or Chromium (or: npx playwright install chromium)",
            "Darwin": "install Google Chrome or Microsoft Edge",
            "Windows": "Microsoft Edge is usually already installed; otherwise install Chrome",
        },
    }
    return hints[tool].get(system, hints[tool]["Linux"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--folder", default=".", help="study folder (default: current folder)")
    ap.add_argument("--no-create", action="store_true", help="only check, create nothing")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.folder)

    created = []
    if not args.no_create:
        for rel in FOLDERS:
            p = os.path.join(root, rel)
            if not os.path.isdir(p):
                os.makedirs(p, exist_ok=True)
                created.append(rel)
        guide = os.path.join(root, "data", "LEEME.txt")
        if not os.path.exists(guide):
            with open(guide, "w", encoding="utf-8") as f:
                f.write(GUIDE)
            created.append("data/LEEME.txt")

    print(f"STUDY FOLDER: {root}")
    print("CREATED: " + (", ".join(created) if created else "nothing (already set up)"))

    print("\nTOOLS")
    py_ok = sys.version_info >= (3, 8)
    print(f"  python    {'ok' if py_ok else 'TOO OLD'}  {platform.python_version()}"
          + ("" if py_ok else "  -> install Python 3.8 or newer from https://python.org"))
    pdft = shutil.which("pdftotext")
    print(f"  pdftotext {'ok' if pdft else 'missing (recommended)'}"
          + ("" if pdft else f"  -> reads PDFs as text and saves a lot of context. "
             f"Install: {install_hint('pdftotext')}"))
    node = shutil.which("node")
    print(f"  node      {'ok' if node else 'missing (optional)'}"
          + ("" if node else f"  -> needed to turn practice exams into PDF automatically; "
             f"without it you get an HTML to print. Install: {install_hint('node')}"))
    br = browser_found()
    print(f"  browser   {'ok' if br else 'missing (optional)'}"
          + (f"  {br}" if br else f"  -> needed for the PDFs. {install_hint('browser')}"))

    print("\nMATERIAL IN data/")
    data = os.path.join(root, "data")
    total = 0
    if os.path.isdir(data):
        for dirpath, dirnames, filenames in os.walk(data):
            dirnames[:] = [d for d in dirnames if not d.startswith((".", "_"))]
            files = [f for f in filenames
                     if os.path.splitext(f)[1].lower() in MATERIAL_EXT and f != "LEEME.txt"
                     and not f.startswith(".") and ":Zone.Identifier" not in f]
            if files:
                rel = os.path.relpath(dirpath, root).replace(os.sep, "/")
                print(f"  {rel}/: {len(files)} file(s)")
                total += len(files)
    if not total:
        print("  (empty) put your past exams, notes and syllabus in data/ (see data/LEEME.txt)")

    print("\nOUTPUTS")
    for rel in ("output/analysis", "output/plans", "output/exams"):
        p = os.path.join(root, rel)
        n = len([d for d in os.listdir(p) if not d.startswith(".")]) if os.path.isdir(p) else 0
        print(f"  {rel}: {n} item(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
