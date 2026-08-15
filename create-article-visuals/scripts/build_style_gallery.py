#!/usr/bin/env python3
"""Rename new style references and build numbered JPEG contact sheets.

Original reference files are renamed only; their image bytes are never re-encoded.
The generated contact sheets are separate JPEG previews for conversation display.
"""

from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


STYLE_RE = re.compile(r"^style-(\d{3})\.jpe?g$", re.IGNORECASE)
JPEG_SUFFIXES = {".jpg", ".jpeg"}


def parse_args() -> argparse.Namespace:
    skill_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description=(
            "将新加入的 JPG 风格参考图稳定编号，并生成用于对话预览的 JPG 缩略图库。"
        )
    )
    parser.add_argument(
        "--style-dir",
        type=Path,
        default=skill_root / "assets" / "style-references",
        help="风格参考图目录。",
    )
    parser.add_argument(
        "--gallery-dir",
        type=Path,
        default=skill_root / "assets",
        help="缩略图库输出目录。",
    )
    parser.add_argument(
        "--rename-new",
        action="store_true",
        help="把尚未编号的 JPG 重命名为 style-001.jpg 等稳定编号。",
    )
    parser.add_argument("--columns", type=int, default=4, help="每页列数。")
    parser.add_argument("--rows", type=int, default=3, help="每页行数。")
    parser.add_argument("--quality", type=int, default=88, help="图库 JPEG 质量。")
    return parser.parse_args()


def list_jpegs(style_dir: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in style_dir.iterdir()
            if path.is_file()
            and not path.name.startswith("._")
            and path.suffix.lower() in JPEG_SUFFIXES
        ),
        key=lambda path: path.name.casefold(),
    )


def rename_new_images(style_dir: Path) -> list[tuple[str, str]]:
    paths = list_jpegs(style_dir)
    used = {
        int(match.group(1))
        for path in paths
        if (match := STYLE_RE.fullmatch(path.name)) is not None
    }
    candidates = [path for path in paths if STYLE_RE.fullmatch(path.name) is None]
    renamed: list[tuple[str, str]] = []
    next_number = 1

    for source in candidates:
        while next_number in used:
            next_number += 1
        if next_number > 999:
            raise RuntimeError("风格参考图超过 999 张，无法继续使用三位编号。")
        target = style_dir / f"style-{next_number:03d}.jpg"
        source.rename(target)
        renamed.append((source.name, target.name))
        used.add(next_number)
        next_number += 1

    return renamed


def numbered_images(style_dir: Path) -> list[tuple[int, Path]]:
    numbered: list[tuple[int, Path]] = []
    unnumbered: list[str] = []
    for path in list_jpegs(style_dir):
        match = STYLE_RE.fullmatch(path.name)
        if match is None:
            unnumbered.append(path.name)
            continue
        numbered.append((int(match.group(1)), path))

    if unnumbered:
        names = "、".join(unnumbered[:5])
        extra = "……" if len(unnumbered) > 5 else ""
        raise RuntimeError(
            f"仍有未编号的 JPG：{names}{extra}；请先加 --rename-new。"
        )
    return sorted(numbered, key=lambda item: item[0])


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_galleries(
    images: list[tuple[int, Path]],
    gallery_dir: Path,
    columns: int,
    rows: int,
    quality: int,
) -> list[Path]:
    if columns < 1 or rows < 1:
        raise ValueError("columns 和 rows 必须大于 0。")
    if not 1 <= quality <= 95:
        raise ValueError("quality 必须在 1 到 95 之间。")

    gallery_dir.mkdir(parents=True, exist_ok=True)
    per_page = columns * rows
    page_count = math.ceil(len(images) / per_page) if images else 0
    canvas_width = 1400
    outer_margin = 36
    gap = 20
    label_height = 54
    cell_width = (canvas_width - 2 * outer_margin - (columns - 1) * gap) // columns
    thumb_height = 190
    cell_height = thumb_height + label_height
    canvas_height = 2 * outer_margin + rows * cell_height + (rows - 1) * gap
    font = load_font(28)
    outputs: list[Path] = []

    for page_index in range(page_count):
        canvas = Image.new("RGB", (canvas_width, canvas_height), "#F4F4F1")
        draw = ImageDraw.Draw(canvas)
        page_items = images[page_index * per_page : (page_index + 1) * per_page]

        for item_index, (number, source) in enumerate(page_items):
            row, column = divmod(item_index, columns)
            x = outer_margin + column * (cell_width + gap)
            y = outer_margin + row * (cell_height + gap)
            draw.rounded_rectangle(
                (x, y, x + cell_width, y + cell_height),
                radius=18,
                fill="#FFFFFF",
                outline="#D8D8D2",
                width=2,
            )

            with Image.open(source) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
                image = ImageOps.contain(
                    image,
                    (cell_width - 20, thumb_height - 20),
                    method=Image.Resampling.LANCZOS,
                )
            image_x = x + (cell_width - image.width) // 2
            image_y = y + (thumb_height - image.height) // 2
            canvas.paste(image, (image_x, image_y))

            label = f"STYLE-{number:03d}"
            bbox = draw.textbbox((0, 0), label, font=font)
            text_width = bbox[2] - bbox[0]
            draw.text(
                (x + (cell_width - text_width) // 2, y + thumb_height + 8),
                label,
                fill="#171717",
                font=font,
            )

        output = gallery_dir / f"style-gallery-{page_index + 1:02d}.jpg"
        temporary = output.with_suffix(".tmp.jpg")
        canvas.save(temporary, format="JPEG", quality=quality, optimize=True)
        temporary.replace(output)
        outputs.append(output)

    expected_names = {path.name for path in outputs}
    for stale in gallery_dir.glob("style-gallery-*.jpg"):
        if stale.name not in expected_names and not stale.name.startswith("._"):
            stale.unlink()
    return outputs


def main() -> int:
    args = parse_args()
    if not args.style_dir.is_dir():
        raise SystemExit(f"风格参考图目录不存在：{args.style_dir}")

    renamed = rename_new_images(args.style_dir) if args.rename_new else []
    images = numbered_images(args.style_dir)
    outputs = build_galleries(
        images,
        args.gallery_dir,
        args.columns,
        args.rows,
        args.quality,
    )

    print(f"REFERENCE_IMAGES {len(images)}")
    print(f"RENAMED {len(renamed)}")
    for old_name, new_name in renamed:
        print(f"{old_name} -> {new_name}")
    print(f"GALLERY_PAGES {len(outputs)}")
    for output in outputs:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
