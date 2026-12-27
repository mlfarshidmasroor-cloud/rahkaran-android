# -*- coding: utf-8 -*-
"""
نقطهٔ ورود اپ. برنامهٔ واقعی در app_impl.py است؛ این فایل فقط یک محافظ است:
اگر بارگذاری یا اجرای برنامهٔ اصلی با خطا مواجه شود (مثلاً یک import ناموفق یا
خطای زمان اجرا)، به‌جای بسته‌شدن بی‌صدای اپ، متن کامل خطا را روی صفحه نشان
می‌دهد تا بشود آن را اسکرین‌شات گرفت یا کپی کرد و فرستاد.
"""
import traceback

from kivy.app import App
from kivy.logger import Logger
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label
from kivy.metrics import dp


def _run_real_app():
    import app_impl
    app_impl.RahkaranApp().run()


class CrashApp(App):
    def __init__(self, err_text, **kw):
        super().__init__(**kw)
        self.err_text = err_text

    def build(self):
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        root.add_widget(Label(
            text="یک خطا رخ داد؛ متن زیر را کپی/اسکرین‌شات کرده و بفرستید:",
            size_hint_y=None, height=dp(40), color=(1, 1, 1, 1),
        ))
        ti = TextInput(
            text=self.err_text,
            readonly=True,
            font_size="12sp",
        )
        root.add_widget(ti)
        return root


if __name__ == "__main__":
    try:
        _run_real_app()
    except Exception:
        tb = traceback.format_exc()
        # قبلاً این خطا فقط روی صفحه (داخل TextInput) نشان داده می‌شد و هرگز در
        # logcat چاپ نمی‌شد؛ حالا آن را هم در لاگ می‌نویسیم تا بتوان از راه دور
        # (بدون نیاز به دسترسی به خود گوشی) آن را خواند.
        Logger.error("DEBUGLOG: CRASH in _run_real_app:\n" + tb)
        CrashApp(tb).run()
