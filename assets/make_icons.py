#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""배너 이미지에서 앱 아이콘(PNG)과 SVG 파비콘을 만든다."""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BANNER = HERE / "banner.png"
CREAM = (247, 245, 239)


def rounded(img: Image.Image, radius_ratio: float = 0.22) -> Image.Image:
    w, h = img.size
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, w * 4 - 1, h * 4 - 1), radius=int(w * 4 * radius_ratio), fill=255
    )
    mask = mask.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), CREAM + (255,))
    out.paste(img.convert("RGBA"), (0, 0), mask)
    return out


def main():
    src = Image.open(BANNER).convert("RGB")
    w, h = src.size
    # 캐릭터 얼굴 중심으로 정사각 크롭
    side = min(h - 120, 760)
    cx = int(w * 0.475)
    top = 120
    box = (max(0, cx - side // 2), top, min(w, cx + side // 2), min(h, top + side))
    face = src.crop(box).resize((512, 512), Image.LANCZOS)
    icon = rounded(face)
    icon.save(HERE / "icon-512.png")
    icon.resize((192, 192), Image.LANCZOS).save(HERE / "icon-192.png")
    icon.resize((180, 180), Image.LANCZOS).save(HERE / "apple-touch-icon.png")
    print("icons written")


if __name__ == "__main__":
    main()
