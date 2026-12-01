"""Check rendered duplex geometry and optionally compare against approved PDF pages."""

import argparse
from pathlib import Path
import re

import pymupdf as fitz


def verify(path, baseline):
    mm = 72 / 25.4
    with fitz.open(path) as pdf:
        assert len(pdf) == 2, path
        front, back = pdf[0], pdf[1]
        for page in pdf:
            assert page.rotation == 0
            assert abs(page.rect.width / mm - 297) < 0.01
            assert abs(page.rect.height / mm - 210) < 0.01
        cuts = [
            item["rect"].x0 for item in front.get_drawings()
            if re.match(r"^\[\s*\d", item.get("dashes") or "")
            and item["rect"].width <= 2 and item["rect"].height >= front.rect.height / 2
            and front.rect.width / 2 < item["rect"].x0 < front.rect.width * 0.95
        ]
        assert cuts and max(cuts) - min(cuts) < 1
        assert "存根" in re.sub(r"\s+", "", front.get_text())
        assert back.get_images()
        clear = back.get_pixmap(
            clip=fitz.Rect(0, 0, back.rect.width - min(cuts) + 4.9 * mm, back.rect.height),
            matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY,
        )
        assert set(clear.samples) == {255}
        if baseline:
            with fitz.open(baseline / path.name) as approved:
                for page in pdf:
                    assert page.get_pixmap().samples == approved[page.number].get_pixmap().samples, (
                        path, page.number + 1, "differs from approved PDF render at 72 DPI"
                    )
        print(f"{path.name}: 2 x A4 landscape; cut {min(cuts) / mm:.2f} mm; back clearance verified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdfs", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    pdfs = sorted(args.pdfs.glob("*.pdf"))
    assert pdfs, args.pdfs
    for pdf in pdfs:
        verify(pdf, args.baseline)


if __name__ == "__main__":
    main()
