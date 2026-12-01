import unittest

import pymupdf as fitz

from docx_a4 import A4_HEIGHT, A4_WIDTH, cut_position


class CutPositionTest(unittest.TestCase):
    def test_requires_a_unique_long_dashed_cut(self):
        with fitz.open() as pdf:
            page = pdf.new_page(width=A4_WIDTH, height=A4_HEIGHT)
            page.draw_line((530, 60), (530, 540), dashes="[4 3] 0")
            self.assertAlmostEqual(cut_position(page), 530)
            page.draw_line((580, 60), (580, 540), dashes="[4 3] 0")
            with self.assertRaisesRegex(ValueError, "多条裁切虚线"):
                cut_position(page)

    def test_rejects_solid_lines_and_interrupted_marks(self):
        with fitz.open() as pdf:
            page = pdf.new_page(width=A4_WIDTH, height=A4_HEIGHT)
            page.draw_line((530, 60), (530, 540))
            for start in (60, 420):
                for y in range(start, start + 110, 7):
                    page.draw_line((580, y), (580, y + 4))
            with self.assertRaisesRegex(ValueError, "未识别到裁切虚线"):
                cut_position(page)
