#!/usr/bin/env python3
"""Generate PWA icons + OG image for 왕글씨 휴무일 계산기 (PIL only, no network)."""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
GREEN = (22, 101, 52, 255)        # #166534
GREEN_DEEP = (20, 83, 45, 255)    # #14532d
GREEN_LIGHT = (134, 239, 172, 255)  # #86efac
WHITE = (255, 255, 255, 255)
KR_FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def draw_content(img: Image.Image, cx: float, cy: float, scale: float, size: int) -> None:
    """Draw the calendar+check glyph centred at (cx, cy) on a size×size canvas.
    Coordinates are designed on a 512 grid then scaled."""
    d = ImageDraw.Draw(img)
    u = scale / 512.0  # one design unit in px

    def R(x0, y0, x1, y1):
        return [cx + (x0 - 256) * u, cy + (y0 - 256) * u, cx + (x1 - 256) * u, cy + (y1 - 256) * u]

    # white sheet
    d.rounded_rectangle(R(100, 132, 412, 424), radius=42 * u, fill=WHITE)
    # light-green header band (top corners rounded)
    d.rounded_rectangle(R(100, 132, 412, 214), radius=42 * u, fill=GREEN_LIGHT, corners=(True, True, False, False))
    # binder rings
    d.rounded_rectangle(R(166, 98, 198, 172), radius=16 * u, fill=GREEN_DEEP)
    d.rounded_rectangle(R(314, 98, 346, 172), radius=16 * u, fill=GREEN_DEEP)
    # check mark
    w = int(44 * u)
    pts = [
        (cx + (172 - 256) * u, cy + (300 - 256) * u),
        (cx + (232 - 256) * u, cy + (360 - 256) * u),
        (cx + (344 - 256) * u, cy + (244 - 256) * u),
    ]
    d.line(pts, fill=GREEN, width=w, joint="curve")
    r = w // 2
    for px, py in (pts[0], pts[1], pts[2]):
        d.ellipse([px - r, py - r, px + r, py + r], fill=GREEN)


def make_icon(size: int, rounded: bool, content_scale: float, out: str) -> None:
    ss = size * 3  # supersample
    img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        d.rounded_rectangle([0, 0, ss - 1, ss - 1], radius=int(ss * 0.22), fill=GREEN)
    else:
        d.rectangle([0, 0, ss, ss], fill=GREEN)
    draw_content(img, ss / 2, ss / 2 + ss * 0.01, ss * content_scale, ss)
    img = img.resize((size, size), Image.LANCZOS)
    img.save(os.path.join(ROOT, out))
    print("wrote", out, size)


def make_og() -> None:
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), GREEN)
    d = ImageDraw.Draw(img)
    # vertical gradient
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(GREEN[i] * (1 - t) + GREEN_DEEP[i] * t) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)

    f_big = ImageFont.truetype(KR_FONT, 116)
    f_mid = ImageFont.truetype(KR_FONT, 74)
    f_sub = ImageFont.truetype(KR_FONT, 44)
    f_url = ImageFont.truetype(KR_FONT, 30)
    f_pill = ImageFont.truetype(KR_FONT, 34)

    # top pill
    pill_text = "무료 · 회원가입 없음"
    pw = d.textlength(pill_text, font=f_pill)
    d.rounded_rectangle([64, 56, 64 + pw + 48, 56 + 62], radius=31, fill=(220, 252, 231))
    d.text((64 + 24, 56 + 9), pill_text, font=f_pill, fill=GREEN_DEEP)

    d.text((60, 138), "오늘 쉬는 날?", font=f_big, fill=WHITE, stroke_width=3, stroke_fill=WHITE)
    d.text((62, 298), "왕글씨 휴무일 계산기", font=f_mid, fill=(220, 252, 231), stroke_width=2, stroke_fill=(220, 252, 231))
    d.text((64, 416), "경비원 격일 · 2근 1휴 · 3근 1휴", font=f_sub, fill=WHITE)
    d.text((64, 546), "sleepspacelab.kr/shift-off-calc", font=f_url, fill=(187, 247, 208))

    # right glyph
    draw_content(img, 1010, 320, 300, 0)

    img.save(os.path.join(ROOT, "og-image.png"), optimize=True)
    print("wrote og-image.png")


if __name__ == "__main__":
    make_icon(512, rounded=True, content_scale=0.92, out="icon-512.png")
    make_icon(192, rounded=True, content_scale=0.92, out="icon-192.png")
    make_icon(512, rounded=False, content_scale=0.78, out="icon-maskable-512.png")
    make_icon(180, rounded=False, content_scale=0.86, out="apple-touch-icon.png")
    make_og()
