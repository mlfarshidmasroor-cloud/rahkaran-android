# -*- coding: utf-8 -*-
"""
کمکی نمایش راست‌به‌چپ فارسی/عربی برای Kivy.
Kivy حروف فارسی را به‌شکل جدا و بدون چسبیدن (بدون شکل‌دهی/ligature) و به ترتیب
منطقی (نه بصری) رسم می‌کند؛ این ماژول هر رشته را قبل از گذاشتن در Label/Button
«شکل‌دهی» (حروف به هم بچسبند) و سپس به ترتیب بصری (راست‌به‌چپ) تبدیل می‌کند.

محدودیت شناخته‌شده: TextInput تایپ زنده را شکل‌دهی نمی‌کند (نشانگر/مکان‌نما با
شکل‌دهی هر ضربه کلید به‌هم می‌ریزد)، پس فیلدهای ورودی متن فارسی تایپی (مثلاً
«عنوان گروه‌بندی») به‌صورت ناپیوسته ولی خوانا نمایش داده می‌شوند.
"""
import arabic_reshaper
from bidi.algorithm import get_display

_cache = {}


def rtl(text):
    """رشته را برای نمایش در Label/Button آماده می‌کند (شکل‌دهی + ترتیب بصری)."""
    text = "" if text is None else str(text)
    cached = _cache.get(text)
    if cached is not None:
        return cached
    try:
        out = get_display(arabic_reshaper.reshape(text))
    except Exception:
        out = text
    if len(_cache) > 2000:
        _cache.clear()
    _cache[text] = out
    return out
