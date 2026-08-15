#!/usr/bin/env python3
"""Inspect image files and compare deterministic properties with platform presets."""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - environment dependent
    raise SystemExit("缺少 Pillow。请先安装：python3 -m pip install Pillow") from exc


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
PRESETS_PATH = Path(__file__).resolve().parents[1] / "references" / "platform-presets.json"


def load_presets() -> dict[str, Any]:
    return json.loads(PRESETS_PATH.read_text(encoding="utf-8"))


def resolve_platform(data: dict[str, Any], value: str | None) -> tuple[str | None, dict[str, Any] | None]:
    if value is None:
        return None, None
    needle = value.strip().casefold()
    for key, platform in data["platforms"].items():
        aliases = [key, platform["display_name"], *platform.get("aliases", [])]
        if needle in {str(alias).casefold() for alias in aliases}:
            return key, platform
    choices = "、".join(item["display_name"] for item in data["platforms"].values())
    raise ValueError(f"未知平台：{value}。可用平台：{choices}")


def collect_files(values: list[str]) -> list[Path]:
    found: list[Path] = []
    for value in values:
        path = Path(value).expanduser()
        if path.is_dir():
            found.extend(
                p for p in path.rglob("*")
                if p.is_file() and not p.name.startswith("._") and p.suffix.lower() in IMAGE_SUFFIXES
            )
        elif path.is_file() and not path.name.startswith("._"):
            found.append(path)
        else:
            found.extend(
                Path(match) for match in glob.glob(value, recursive=True)
                if Path(match).is_file() and not Path(match).name.startswith("._")
            )
    return sorted({p.resolve() for p in found if p.suffix.lower() in IMAGE_SUFFIXES})


def severity(rule: str, strict: bool) -> str:
    if rule == "official-hard" or strict:
        return "error"
    return "warning"


def add_issue(issues: list[dict[str, str]], level: str, code: str, message: str) -> None:
    issues.append({"level": level, "code": code, "message": message})


def inspect_image(path: Path, role: dict[str, Any] | None, strict: bool) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    with Image.open(path) as image:
        width, height = image.size
        image_format = (image.format or path.suffix.lstrip(".")).upper()
        if image_format == "JPG":
            image_format = "JPEG"
        bands = image.getbands()
        has_alpha = "A" in bands or "transparency" in image.info
        frames = int(getattr(image, "n_frames", 1))
        info = {
            "path": str(path),
            "width": width,
            "height": height,
            "ratio": round(width / height, 6) if height else None,
            "format": image_format,
            "mode": image.mode,
            "has_alpha": has_alpha,
            "frames": frames,
            "bytes": path.stat().st_size,
            "megabytes": round(path.stat().st_size / 1024 / 1024, 3),
        }

    if role:
        rules = role.get("rules", {})
        target_width = role.get("width")
        target_height = role.get("height")
        if target_width and target_height:
            if (width, height) != (target_width, target_height):
                level = severity(rules.get("size", "skill-recommended"), strict)
                add_issue(issues, level, "pixel-size", f"像素为 {width}×{height}，目标为 {target_width}×{target_height}")
            target_ratio = target_width / target_height
            if abs(width / height - target_ratio) > 0.002:
                level = severity(rules.get("size", "skill-recommended"), strict)
                add_issue(issues, level, "aspect-ratio", f"比例 {width / height:.4f} 与目标 {target_ratio:.4f} 不一致")
        elif target_width and width > target_width:
            level = severity(rules.get("size", "skill-recommended"), strict)
            add_issue(issues, level, "max-width", f"宽度 {width}px 超过建议/限制 {target_width}px")

        allowed = {fmt.upper().replace("JPG", "JPEG") for fmt in role.get("allowed_formats", [])}
        if allowed and image_format not in allowed:
            level = severity(rules.get("format", "skill-recommended"), strict)
            add_issue(issues, level, "format", f"格式 {image_format} 不在允许/建议范围：{', '.join(sorted(allowed))}")

        max_bytes = role.get("max_bytes")
        if max_bytes and path.stat().st_size > max_bytes:
            level = severity(rules.get("max_bytes", "skill-recommended"), strict)
            add_issue(issues, level, "file-size", f"文件 {path.stat().st_size} bytes 超过 {max_bytes} bytes")

        if role.get("format") == "JPEG" and has_alpha:
            add_issue(issues, "warning", "alpha", "目标为 JPEG，但源图包含透明通道；导出时需指定底色")

    status = "fail" if any(issue["level"] == "error" for issue in issues) else "warn" if issues else "pass"
    return {
        **info,
        "status": status,
        "issues": issues,
        "manual_checks": [
            "重要文字、数字和英文拼写准确",
            "关键内容位于安全区域，缩略图裁切后仍可识别",
            "个人IP主要特征保持一致",
            "头图和正文配图具有系列感",
            "无明显拉伸、模糊、低清、伪文字或生成瑕疵"
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="检查图片像素、比例、格式、透明通道和文件大小。")
    parser.add_argument("inputs", nargs="+", help="图片、目录或 glob 表达式")
    parser.add_argument("--platform", help="平台中文名或键名；省略时只输出基础属性")
    parser.add_argument("--role", choices=["cover", "share", "body"], default="cover", help="图片用途")
    parser.add_argument("--strict", action="store_true", help="把推荐规格偏差也视为错误")
    parser.add_argument("--json-out", type=Path, help="保存完整 JSON 检查结果")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    files = collect_files(args.inputs)
    if not files:
        print("未找到可检查的图片。", file=sys.stderr)
        return 2

    data = load_presets()
    try:
        platform_key, platform = resolve_platform(data, args.platform)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    role = None
    if platform:
        role = platform.get("roles", {}).get(args.role)
        if role is None:
            print(f"{platform['display_name']} 没有 {args.role} 预设。", file=sys.stderr)
            return 2

    results = [inspect_image(path, role, args.strict) for path in files]
    payload = {
        "verified_date": data["verified_date"],
        "platform": platform_key,
        "platform_name": platform["display_name"] if platform else None,
        "role": args.role if platform else None,
        "strict": args.strict,
        "results": results,
        "summary": {
            "total": len(results),
            "pass": sum(item["status"] == "pass" for item in results),
            "warn": sum(item["status"] == "warn" for item in results),
            "fail": sum(item["status"] == "fail" for item in results),
        },
    }

    for item in results:
        print(f"[{item['status'].upper()}] {item['path']} — {item['width']}×{item['height']} {item['format']} {item['megabytes']}MB alpha={item['has_alpha']}")
        for issue in item["issues"]:
            print(f"  - {issue['level'].upper()}: {issue['message']} ({issue['code']})")
    print("SUMMARY", json.dumps(payload["summary"], ensure_ascii=False))

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON {args.json_out.resolve()}")

    return 1 if payload["summary"]["fail"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
