#!/usr/bin/env python3
"""
کمک کوچک برای تست CI: در یک اسکرین‌شات، ستونی عمودی (x ثابت) را اسکن می‌کند و
محدوده‌هایی را پیدا می‌کند که رنگ پیکسل نزدیک به رنگ هدف باشد (یعنی یک دکمه با
آن رنگ پس‌زمینه از آنجا رد می‌شود). به‌جای حدس‌زدن مختصات تپ، مختصات واقعی را
از روی خودِ تصویر پیدا می‌کند تا با تغییر جزئی چیدمان (مثل عوض شدن متن) خراب نشود.

خروجی: فقط عدد Y وسط باندِ انتخاب‌شده (یا "NONE" و کد خروج ۱ اگر پیدا نشد).

استفاده:
  pixel_tap.py SCREENSHOT.png X R G B [TOL] [INDEX] [--last]
"""
import sys
from PIL import Image


def find_bands(png_path, x, color, tol=12, y_range=None, min_len=20):
    """
    توجه: بعضی رنگ‌های برنامه (مثلاً پس‌زمینهٔ دکمهٔ «انتخاب فایل» (237,242,255) و
    پس‌زمینهٔ کلی صفحه (234,241,252)) خیلی به هم نزدیک‌اند، و لبهٔ محو (anti-alias)
    گوشهٔ گردِ کارت‌ها می‌تواند یکی‌دو پیکسل با رنگی تصادفاً نزدیک به رنگ هدف تولید
    کند. برای حذف این نویز، فقط باندهایی که واقعاً به اندازهٔ یک دکمهٔ واقعی بلندند
    (min_len) را می‌پذیریم.
    """
    im = Image.open(png_path).convert("RGB")
    w, h = im.size
    y0, y1 = y_range if y_range else (0, h)
    bands = []
    in_band = False
    start = None
    last_y = y0
    for y in range(y0, y1):
        last_y = y
        px = im.getpixel((x, y))
        match = all(abs(px[i] - color[i]) <= tol for i in range(3))
        if match and not in_band:
            in_band = True
            start = y
        elif not match and in_band:
            in_band = False
            if (y - 1) - start + 1 >= min_len:
                bands.append((start, y - 1))
    if in_band and last_y - start + 1 >= min_len:
        bands.append((start, last_y))
    return bands


def main():
    args = sys.argv[1:]
    use_last = "--last" in args
    args = [a for a in args if a != "--last"]
    png = args[0]
    x = int(args[1])
    color = (int(args[2]), int(args[3]), int(args[4]))
    tol = int(args[5]) if len(args) > 5 else 12
    idx = int(args[6]) if len(args) > 6 else 0
    min_len = int(args[7]) if len(args) > 7 else 20

    bands = find_bands(png, x, color, tol, min_len=min_len)
    if not bands:
        print("NONE")
        sys.exit(1)
    s, e = bands[-1] if use_last else bands[idx] if idx < len(bands) else (None, None)
    if s is None:
        print("NONE")
        sys.exit(1)
    print((s + e) // 2)


if __name__ == "__main__":
    main()
