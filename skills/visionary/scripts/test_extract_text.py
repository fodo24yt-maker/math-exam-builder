#!/usr/bin/env python3
"""Tests for extract_text.py. Run:  python3 skills/visionary/scripts/test_extract_text.py

The text-level functions are tested on synthetic pages, so poppler is not needed.
The last test runs the full inventory on a tiny generated PDF only if pdftotext exists.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_text as et  # noqa: E402

SOLVED = """Ejercicio 1
Calcular la integral de f en D.
    A) 8
    B) 36
Solución: Observar que la región D es la siguiente
= 32 + 4 = 36
Respuesta: B.
Ejercicio 2
Estudiar la continuidad de f en (0,0).
Solución:
Por coordenadas polares...
"""

NOTES = ["Índice general\n1. Continuidad . . . . . . . 3\n   1.1. Límites . . . . . . . 4\n",
         "Capítulo 1\nContinuidad\n",
         "Definición 1.1. Una función es continua si...\nTeorema 1.2 (Weierstrass). Sea C compacto...\n"
         "Demostración. Supongamos...\nEl Teorema 1.2 que probamos recién se usa luego.\n3",
         "4\nImportante\nNo se puede pasar el curso sin esto.\n"]


class TextTests(unittest.TestCase):
    def test_normalize_accents_and_not_equal(self):
        self.assertEqual(et.normalize("Ingenierı́a"), "Ingeniería")
        self.assertEqual(et.normalize("x �= y"), "x ≠ y")
        self.assertEqual(et.normalize("deﬁnida"), "definida")

    def test_strip_solutions_keeps_statements(self):
        out = et.strip_solutions(SOLVED)
        self.assertIn("Calcular la integral", out)
        self.assertIn("Estudiar la continuidad", out)
        self.assertIn("B) 36", out)
        self.assertNotIn("32 + 4", out)
        self.assertNotIn("Respuesta", out)
        self.assertNotIn("polares", out)
        self.assertEqual(out.count("[solution omitted]"), 2)

    def test_compress(self):
        self.assertEqual(et.compress(["1", "2", "3", "7", "9", "10"]), "1-3,7,9-10")
        self.assertEqual(et.compress([]), "")

    def test_guess_exam_from_first_page_and_name(self):
        pages = ["Universidad de la República\nSegundo Semestre 2020\nSegundo parcial – 5 de diciembre de 2020\n"]
        kind, sol, year, term, ev, date, _ = et.guess("segundo_parcial_sol.pdf", pages)
        self.assertEqual((kind, sol, year, term, ev, date), ("past_exam", True, "2020", "S2", "P2", "2020-12-05"))

    def test_guess_year_from_filename_with_underscore(self):
        _, _, year, _, ev, _, _ = et.guess("2021_segundoParcial.pdf", ["2do. parcial - Cálculo\n"])
        self.assertEqual((year, ev), ("2021", "P2"))

    def test_guess_practice_and_long_notes(self):
        self.assertEqual(et.guess("P6.pdf", ["II Semestre 2026\nPráctico 6 – Límites\n"])[0], "practice")
        self.assertEqual(et.guess("notas.pdf", ["Notas de curso\n"] + ["x"] * 40)[0], "notes")

    def test_outline_lists_numbered_statements_proofs_boxes(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "notes.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\f".join(NOTES) + "\f")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                et.main(["outline", path])
            out = buf.getvalue()
            self.assertIn("Continuidad", out)                      # TOC
            self.assertIn("Capítulo 1: Continuidad", out)          # chapter opening
            self.assertIn("Teorema 1.2 (Weierstrass)", out)
            self.assertIn("[proof ~", out)
            self.assertNotIn("probamos", out)                      # mid-text mention is not a statement
            self.assertIn("<box: Importante>", out)
        finally:
            shutil.rmtree(tmp)


@unittest.skipUnless(shutil.which("pdftotext"),
                     "pdftotext not installed")
class InventoryTests(unittest.TestCase):
    def test_inventory_skips_zone_identifier_and_flags_duplicates(self):
        tmp = tempfile.mkdtemp()
        try:
            src = os.path.join(tmp, "in")
            os.makedirs(src)
            pdf = minimal_pdf("Segundo parcial 2023")
            for name in ("a.pdf", "b.pdf"):
                with open(os.path.join(src, name), "wb") as fh:
                    fh.write(pdf)
            with open(os.path.join(src, "a.pdf:Zone.Identifier"), "w") as fh:
                fh.write("[ZoneTransfer]\nZoneId=3\n")
            out = os.path.join(tmp, "out")
            with contextlib.redirect_stdout(io.StringIO()):
                et.main(["inventory", src, "--out", out])
            import csv
            with open(os.path.join(out, "inventory.csv"), encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["dup_of"], "a.pdf")
            self.assertEqual(rows[0]["kind"], "past_exam")
            self.assertTrue(os.path.exists(os.path.join(out, "_text", "a.txt")))
        finally:
            shutil.rmtree(tmp)


def minimal_pdf(text):
    """A one-page PDF with a single line of Helvetica text, built by hand."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


if __name__ == "__main__":
    unittest.main()
