#!/usr/bin/env python3
"""将两页 A3 的 DOCX 转为横向 A4 双面打印 PDF，第二页靠右。"""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import pymupdf as fitz

VERSION = "0.1.0"
MM = 72 / 25.4
A4_WIDTH = 297 * MM
A4_HEIGHT = 210 * MM
PAGE_MARGIN = 8 * MM
CUT_MARGIN = 5 * MM
CROP_PADDING = 2 * MM


def is_a3(page, width_mm, height_mm):
    return (
        page.rotation == 0
        and abs(page.rect.width - width_mm * MM) <= 2 * MM
        and abs(page.rect.height - height_mm * MM) <= 2 * MM
    )


def cut_position(page):
    candidates = []
    for path in page.get_drawings():
        box = path["rect"]
        dash = path.get("dashes") or ""
        # 模板的裁切线是独立的长竖虚线。
        if (
            re.match(r"^\[\s*\d", dash)
            and box.width <= 2
            and (box & page.rect).height >= page.rect.height / 2
            and page.rect.width / 2 < box.x0 < page.rect.width * 0.95
        ):
            candidates.append(box.x0)
    if not candidates:
        raise ValueError("第 1 页未识别到裁切虚线。")
    if max(candidates) - min(candidates) > 1:
        raise ValueError("第 1 页识别到多条裁切虚线，无法确定保留区。")
    return min(candidates)


def ink_bounds(page):
    """在 144 DPI 下测量可见内容的外框，实际写入 PDF 时保留矢量。"""
    scale = 2
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    samples = pix.samples
    left, right, top, bottom = pix.width, 0, pix.height, 0
    for y in range(pix.height):
        start = y * pix.stride
        row = samples[start:start + pix.width]
        from_left = row.lstrip(b"\xff")
        if from_left:
            left = min(left, pix.width - len(from_left))
            right = max(right, len(row.rstrip(b"\xff")))
            top = min(top, y)
            bottom = y + 1
    if bottom == 0:
        raise ValueError("第 2 页没有可见内容。")
    return fitz.Rect(left / scale, top / scale, right / scale, bottom / scale) & page.rect


def make_a4(input_pdf, output_pdf):
    with fitz.open(input_pdf) as source, fitz.open() as result:
        if len(source) != 2 or not is_a3(source[0], 420, 297) or not is_a3(source[1], 297, 420):
            raise ValueError("导出的 PDF 应为两页，依次为横向 A3、纵向 A3。")
        front = result.new_page(width=A4_WIDTH, height=A4_HEIGHT)
        front.show_pdf_page(front.rect, source, 0)
        cut_x = cut_position(front)

        # 横向纸短边翻转后，正面的裁切线对应背面的镜像坐标。
        back_limit = max(A4_WIDTH - cut_x + CUT_MARGIN, PAGE_MARGIN)
        right = A4_WIDTH - PAGE_MARGIN
        bounds = ink_bounds(source[1])
        crop = fitz.Rect(
            bounds.x0 - CROP_PADDING, bounds.y0 - CROP_PADDING,
            bounds.x1 + CROP_PADDING, bounds.y1 + CROP_PADDING,
        ) & source[1].rect
        front_scale = min(A4_WIDTH / source[0].rect.width, A4_HEIGHT / source[0].rect.height)
        scale = min(
            front_scale,
            (right - back_limit) / crop.width,
            (A4_HEIGHT - 2 * PAGE_MARGIN) / crop.height,
        )
        top = (A4_HEIGHT - crop.height * scale) / 2
        place = fitz.Rect(
            right - crop.width * scale, top, right, top + crop.height * scale,
        )
        back = result.new_page(width=A4_WIDTH, height=A4_HEIGHT)
        back.show_pdf_page(place, source, 1, clip=crop)
        if ink_bounds(back).x0 < back_limit - 0.5:
            raise ValueError("第 2 页可见内容超出裁切安全区。")
        result.save(output_pdf, garbage=3, deflate=True)
        return cut_x / MM


def export_pdf(soffice, source, work):
    env = os.environ.copy()
    if env.get("_DOC_A4_BUNDLED_WRITER"):
        # The package's shell launcher supplies Writer's own library path.
        env.pop("LD_LIBRARY_PATH", None)
    # LibreOffice needs the system library search path, restored after the frozen app starts.
    if getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    pdf = work / (source.stem + ".pdf")
    run = subprocess.run([
        soffice, "-env:UserInstallation=" + (work / "profile").as_uri(), "--headless",
        "--convert-to", "pdf:writer_pdf_Export", "--outdir", str(work), str(source),
    ], capture_output=True, text=True, errors="replace", timeout=120, env=env)
    if run.returncode or not pdf.is_file() or pdf.stat().st_size == 0:
        detail = (run.stderr + "\n" + run.stdout).strip()
        raise ValueError("LibreOffice 导出失败。" + (" " + detail if detail else ""))
    return pdf


def input_path(prompt):
    value = input(prompt)
    if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
        value = value[1:-1]
    return Path(value).expanduser() if value else None


def main():
    parser = argparse.ArgumentParser(prog="doc-a4", description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    parser.add_argument("--check", action="store_true", help="检查 PDF 引擎及 LibreOffice Writer 导出")
    parser.add_argument("input", nargs="?", type=Path, help="DOCX 文件或存放 DOCX 的目录")
    parser.add_argument("output", nargs="?", type=Path, help="输出目录，默认使用 A4_PDF")
    args = parser.parse_args()
    soffice = os.environ.get("_DOC_A4_BUNDLED_WRITER") or shutil.which("soffice") or shutil.which("libreoffice")
    if args.check:
        if args.input or args.output:
            parser.error("--check 无需输入或输出路径。")
        if not soffice:
            parser.error("找不到 LibreOffice Writer，请先安装。")
        with TemporaryDirectory(prefix="doc-a4-check-") as directory:
            work = Path(directory).resolve()
            probe = work / "writer-check.txt"
            probe.write_text("doc-a4 Writer check", encoding="utf-8")
            with fitz.open(export_pdf(soffice, probe, work)) as pdf:
                if not pdf or "doc-a4 Writer check" not in pdf[0].get_text():
                    raise ValueError("LibreOffice Writer 检查未能生成有效的 PDF。")
        status = f"doc-a4 {VERSION}，PyMuPDF {fitz.VersionBind}，LibreOffice Writer 导出可用。"
        if os.environ.get("_DOC_A4_BUNDLED_WRITER"):
            version = Path(soffice).with_name("writer-version").read_text(encoding="utf-8").strip()
            status += f" 内置 Writer {version}，Python {sys.version.split()[0]}。"
        print(status)
        return 0

    interactive = args.input is None
    source = input_path("请输入 DOCX 文件或原件目录路径（直接回车退出）：") if interactive else args.input
    if source is None:
        return 0
    source = source.expanduser().resolve()
    entries = sorted(source.iterdir()) if source.is_dir() else [source]
    files = [
        path for path in entries
        if path.suffix.lower() == ".docx" and not path.name.startswith("~$") and path.is_file()
    ]
    if not files:
        parser.error("没有找到 DOCX 文件。")
    if len({path.stem for path in files}) != len(files):
        parser.error("有多个 DOCX 对应同一个 PDF 文件名。")
    if not soffice:
        parser.error("找不到 LibreOffice Writer，请先安装。")
    default_output = (source if source.is_dir() else source.parent) / "A4_PDF"
    output = input_path(f"请输入输出目录（回车使用 {default_output}）：") if interactive else args.output
    output = (output or default_output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    failures = 0
    with TemporaryDirectory(prefix="docx-a4-") as work_dir:
        work = Path(work_dir).resolve()
        for docx in files:
            a3 = work / (docx.stem + ".pdf")
            target = output / a3.name
            try:
                export_pdf(soffice, docx, work)
                with TemporaryDirectory(prefix=".a4-", dir=output) as staged_dir:
                    staged = Path(staged_dir) / "result.pdf"
                    cut_mm = make_a4(a3, staged)
                    staged.replace(target)
                print(f"成功 {target.name}  裁切线距左边 {cut_mm:.1f} mm")
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                failures += 1
                print(f"失败 {docx.name}  {error}", file=sys.stderr)
            finally:
                if a3.exists():
                    a3.unlink()
    print(f"共 {len(files)} 份，成功 {len(files) - failures} 份，失败 {failures} 份。")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        original_directory = os.environ.pop("_DOC_A4_WORKING_DIRECTORY", None)
        if original_directory:
            os.chdir(original_directory)
        sys.exit(main())
    except EOFError:
        sys.exit(0)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
