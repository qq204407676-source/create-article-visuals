#!/usr/bin/env python3
"""Export a high-resolution master to deterministic platform image presets."""

from __future__ import annotations

import argparse
import io
import json
import shutil
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageColor, ImageOps
except ImportError as exc:  # pragma: no cover - environment dependent
    raise SystemExit("缺少 Pillow。请先安装：python3 -m pip install Pillow") from exc


PRESETS_PATH = Path(__file__).resolve().parents[1] / "references" / "platform-presets.json"
ROLE_LABELS = {"cover": "头图", "share": "分享图", "body": "配图"}
ASCII_LABELS = {"cover": "cover", "share": "share", "body": "figure"}
VARIANT_LABELS = {"no-title": "无标题", "titled": "含标题"}
ASCII_VARIANT_LABELS = {"no-title": "no-title", "titled": "titled"}


def load_presets() -> dict[str, Any]:
    return json.loads(PRESETS_PATH.read_text(encoding="utf-8"))


def resolve_platform(data: dict[str, Any], value: str) -> tuple[str, dict[str, Any]]:
    needle = value.strip().casefold()
    for key, platform in data["platforms"].items():
        aliases = [key, platform["display_name"], *platform.get("aliases", [])]
        if needle in {str(alias).casefold() for alias in aliases}:
            return key, platform
    choices = "、".join(item["display_name"] for item in data["platforms"].values())
    raise ValueError(f"未知平台：{value}。可用平台：{choices}")


def parse_background(value: str) -> tuple[int, int, int, int]:
    if value.casefold() == "transparent":
        return (0, 0, 0, 0)
    rgb = ImageColor.getrgb(value)
    return (*rgb[:3], 255)


def ensure_no_upscale(scale: float, allow_upscale: bool, source: tuple[int, int], target: tuple[int, int]) -> None:
    if scale > 1.000001 and not allow_upscale:
        raise ValueError(f"源图 {source[0]}×{source[1]} 小于目标 {target[0]}×{target[1]}，默认拒绝上采样；请换高清母版或显式使用 --allow-upscale")


def fit_fixed_canvas(
    image: Image.Image,
    target: tuple[int, int],
    fit: str,
    focal_x: float,
    focal_y: float,
    background: tuple[int, int, int, int],
    allow_upscale: bool,
) -> Image.Image:
    source_width, source_height = image.size
    target_width, target_height = target
    if fit == "cover":
        scale = max(target_width / source_width, target_height / source_height)
        ensure_no_upscale(scale, allow_upscale, image.size, target)
        resized_width = max(target_width, round(source_width * scale))
        resized_height = max(target_height, round(source_height * scale))
        resized = image.resize((resized_width, resized_height), Image.Resampling.LANCZOS)
        left = round((resized_width - target_width) * focal_x)
        top = round((resized_height - target_height) * focal_y)
        left = min(max(left, 0), resized_width - target_width)
        top = min(max(top, 0), resized_height - target_height)
        return resized.crop((left, top, left + target_width, top + target_height))

    scale = min(target_width / source_width, target_height / source_height)
    ensure_no_upscale(scale, allow_upscale, image.size, target)
    resized_width = max(1, round(source_width * scale))
    resized_height = max(1, round(source_height * scale))
    resized = image.resize((resized_width, resized_height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", target, background)
    left = round((target_width - resized_width) * focal_x)
    top = round((target_height - resized_height) * focal_y)
    canvas.alpha_composite(resized.convert("RGBA"), (left, top))
    return canvas


def fit_max_width(image: Image.Image, target_width: int, allow_upscale: bool) -> Image.Image:
    source_width, source_height = image.size
    if source_width == target_width or (source_width < target_width and not allow_upscale):
        return image.copy()
    scale = target_width / source_width
    target_height = max(1, round(source_height * scale))
    return image.resize((target_width, target_height), Image.Resampling.LANCZOS)


def flatten_alpha(image: Image.Image, background: tuple[int, int, int, int]) -> Image.Image:
    rgba = image.convert("RGBA")
    base = Image.new("RGBA", rgba.size, background)
    base.alpha_composite(rgba)
    return base.convert("RGB")


def encode_image(
    image: Image.Image,
    image_format: str,
    max_bytes: int | None,
    hard_limit: bool,
    background: tuple[int, int, int, int],
) -> tuple[bytes, int | None, str | None]:
    image_format = image_format.upper().replace("JPG", "JPEG")
    if image_format == "JPEG":
        rgb = flatten_alpha(image, background)
        last: bytes | None = None
        last_quality: int | None = None
        for quality in range(95, 39, -5):
            buffer = io.BytesIO()
            rgb.save(buffer, format="JPEG", quality=quality, optimize=True, progressive=True, subsampling=0)
            payload = buffer.getvalue()
            last, last_quality = payload, quality
            if max_bytes is None or len(payload) <= max_bytes:
                return payload, quality, None
        assert last is not None
        message = f"JPEG 在质量 {last_quality} 时仍为 {len(last)} bytes，超过限制 {max_bytes} bytes"
        if hard_limit:
            raise ValueError(message)
        return last, last_quality, message

    buffer = io.BytesIO()
    if image_format == "PNG":
        image.save(buffer, format="PNG", optimize=True, compress_level=9)
    else:
        image.save(buffer, format=image_format)
    payload = buffer.getvalue()
    warning = None
    if max_bytes is not None and len(payload) > max_bytes:
        warning = f"{image_format} 为 {len(payload)} bytes，超过限制/建议 {max_bytes} bytes"
        if hard_limit:
            raise ValueError(warning)
    return payload, None, warning


def choose_format(role: dict[str, Any], forced: str, content_type: str) -> str:
    if forced != "auto":
        result = forced.upper().replace("JPG", "JPEG")
    elif content_type == "photo":
        result = "JPEG"
    elif content_type == "diagram":
        result = "PNG"
    else:
        result = role["format"].upper()
    allowed = {fmt.upper().replace("JPG", "JPEG") for fmt in role.get("allowed_formats", [])}
    if allowed and result not in allowed:
        if forced == "auto":
            result = role["format"].upper()
        else:
            raise ValueError(f"强制格式 {result} 不在平台允许/建议范围：{', '.join(sorted(allowed))}")
    return result


def extension_for(image_format: str) -> str:
    return ".jpg" if image_format == "JPEG" else f".{image_format.lower()}"


def write_file(path: Path, payload: bytes, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"目标已存在，不覆盖：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="将高清母版等比裁切、缩放或留白导出为平台规格，不拉伸图片。")
    parser.add_argument("source", type=Path, help="高清母版图片")
    parser.add_argument("--platform", nargs="+", required=True, help="一个或多个平台中文名/键名")
    parser.add_argument("--role", choices=["cover", "share", "body"], default="cover", help="输出用途")
    parser.add_argument("--variant", choices=["no-title", "titled"], help="头图版本；双版本交付时分别使用 no-title 和 titled")
    parser.add_argument("--output-dir", type=Path, required=True, help="输出目录")
    parser.add_argument("--index", type=int, default=1, help="文件编号，默认 1")
    parser.add_argument("--fit", choices=["cover", "contain"], default="cover", help="固定画布采用裁切填满或等比留白")
    parser.add_argument("--focal-x", type=float, default=0.5, help="水平焦点 0~1，默认居中")
    parser.add_argument("--focal-y", type=float, default=0.5, help="垂直焦点 0~1，默认居中")
    parser.add_argument("--background", default="#FFFFFF", help="留白/JPEG透明区域底色，默认 #FFFFFF；PNG 可用 transparent")
    parser.add_argument("--format", choices=["auto", "jpg", "jpeg", "png"], default="auto", help="输出格式")
    parser.add_argument("--content-type", choices=["auto", "photo", "diagram"], default="auto", help="正文图自动格式依据")
    parser.add_argument("--allow-upscale", action="store_true", help="显式允许低分辨率源图上采样")
    parser.add_argument("--overwrite", action="store_true", help="覆盖同名输出；默认拒绝")
    parser.add_argument("--report", type=Path, help="保存 JSON 导出报告")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if not args.source.is_file():
        print(f"源图不存在：{args.source}", file=sys.stderr)
        return 2
    if not (0 <= args.focal_x <= 1 and 0 <= args.focal_y <= 1):
        print("焦点必须在 0~1 之间。", file=sys.stderr)
        return 2
    if args.index < 1:
        print("编号必须大于 0。", file=sys.stderr)
        return 2
    if args.variant and args.role != "cover":
        print("--variant 仅适用于 --role cover。", file=sys.stderr)
        return 2

    data = load_presets()
    background = parse_background(args.background)
    try:
        with Image.open(args.source) as opened:
            master = ImageOps.exif_transpose(opened).convert("RGBA")
    except Exception as exc:
        print(f"无法读取源图：{exc}", file=sys.stderr)
        return 2

    reports: list[dict[str, Any]] = []
    had_error = False
    for platform_value in args.platform:
        try:
            key, platform = resolve_platform(data, platform_value)
            role = platform.get("roles", {}).get(args.role)
            if role is None:
                raise ValueError(f"{platform['display_name']} 没有 {args.role} 预设")
            image_format = choose_format(role, args.format, args.content_type)
            target_width, target_height = role["width"], role["height"]
            if target_height is None:
                output_image = fit_max_width(master, target_width, args.allow_upscale)
            else:
                output_image = fit_fixed_canvas(
                    master,
                    (target_width, target_height),
                    args.fit,
                    args.focal_x,
                    args.focal_y,
                    background,
                    args.allow_upscale,
                )

            max_rule = role.get("rules", {}).get("max_bytes", "skill-recommended")
            payload, quality, warning = encode_image(
                output_image,
                image_format,
                role.get("max_bytes"),
                max_rule == "official-hard",
                background,
            )
            suffix = extension_for(image_format)
            variant_suffix = f"-{VARIANT_LABELS[args.variant]}" if args.variant else ""
            filename = f"{ROLE_LABELS[args.role]}{args.index:02d}{variant_suffix}-{platform['display_name']}{suffix}"
            target_path = args.output_dir / filename
            write_file(target_path, payload, args.overwrite)

            ascii_path = None
            if platform.get("ascii_upload_names"):
                ascii_variant = f"-{ASCII_VARIANT_LABELS[args.variant]}" if args.variant else ""
                ascii_path = args.output_dir / f"{ASCII_LABELS[args.role]}-{args.index:02d}{ascii_variant}{suffix}"
                if ascii_path.resolve() != target_path.resolve():
                    if ascii_path.exists() and not args.overwrite:
                        raise FileExistsError(f"目标已存在，不覆盖：{ascii_path}")
                    shutil.copyfile(target_path, ascii_path)

            report = {
                "status": "warn" if warning else "pass",
                "platform": key,
                "platform_name": platform["display_name"],
                "role": args.role,
                "variant": args.variant,
                "source": str(args.source.resolve()),
                "output": str(target_path.resolve()),
                "ascii_upload_copy": str(ascii_path.resolve()) if ascii_path else None,
                "width": output_image.width,
                "height": output_image.height,
                "format": image_format,
                "bytes": len(payload),
                "jpeg_quality": quality,
                "fit": args.fit if target_height is not None else "max-width",
                "warning": warning,
                "safe_area": role.get("safe_area"),
            }
            reports.append(report)
            print(f"[{report['status'].upper()}] {target_path} — {output_image.width}×{output_image.height} {image_format} {len(payload)} bytes")
            if ascii_path:
                print(f"  上传副本：{ascii_path}")
            if warning:
                print(f"  - {warning}")
        except Exception as exc:
            had_error = True
            reports.append({"status": "fail", "platform_input": platform_value, "error": str(exc)})
            print(f"[FAIL] {platform_value}: {exc}", file=sys.stderr)

    payload = {
        "verified_date": data["verified_date"],
        "source": str(args.source.resolve()),
        "results": reports,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"REPORT {args.report.resolve()}")
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
