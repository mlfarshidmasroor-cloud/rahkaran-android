# -*- coding: utf-8 -*-
"""
ابزار ایمپورت راهکاران — نسخه اندروید (Kivy)
۵ بخش دقیقاً مثل نسخهٔ ویندوز: اعلامیه قیمت، گروه‌بندی حراج رنگی، گروه‌بندی
تخفیف ثابت، گروه‌بندی اوت‌لت، موجودی فروشگاه. (فاکتورساز در این نسخه نیست.)

منطق پردازش اکسل‌ها دقیقاً همان core.py دسکتاپ است (بدون تغییر).
"""
import json
import os
import threading
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.logger import Logger
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ListProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import platform

import core
from rtl import rtl

# ---------------------------------------------------------------- پرمیژن اندروید
# توجه: این درخواست را عمداً اینجا (سطح ماژول، قبل از ساخته‌شدن پنجره/UI) صدا
# نمی‌زنیم. طبق تجربهٔ شناخته‌شدهٔ جامعهٔ Kivy (و تأیید نگهدارندهٔ
# python-for-android)، صدا زدن request_permissions پیش از آماده‌شدن UI می‌تواند
# باعث شود بعداً، هر بار برنامه از یک اکتیویتی دیگر (مثل انتخاب‌گر فایل اندروید)
# برمی‌گردد، صفحه کاملاً سیاه/بدون رندر بماند؛ این دقیقاً همان مشکلی بود که با
# شواهد ایمولاتور (صفحه‌ای که حتی بعد از ۲۰ ثانیه هم رندر نمی‌شد) تأیید شد.
# به‌جای آن، درخواست را در RahkaranApp.on_start (بعد از ساخته‌شدن کامل UI) انجام
# می‌دهیم.
def _request_storage_permissions():
    if platform != "android":
        return
    try:
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])
    except Exception:
        pass


def _disable_force_dark():
    """اندروید ۱۰ به بعد، وقتی حالت تاریک سیستم روشن است و برنامه صراحتاً
    پشتیبانی از آن را اعلام نکرده باشد، به‌صورت خودکار سعی می‌کند رنگ‌های
    روشنِ صفحه را با یک فیلتر گرافیکی («Force Dark») تیره کند — حتی برای
    محتوایی که مستقیماً با OpenGL (مثل Kivy) رسم می‌شود. همین دقیقاً باگی
    بود که کاربر دید: پس‌زمینهٔ سفید/روشنِ بعضی ویجت‌ها (مثلاً پاپ‌آپ «قیمت
    دستی») سیاه/نامرئی می‌شد در حالی‌که دکمه‌ها و متن‌ها درست دیده می‌شدند —
    یک «رندر فریزشده» واقعی نبود، بلکه یک فیلتر رنگیِ ناخواسته بود که روی
    گوشی‌هایی با حالت تاریک سیستمی فعال اتفاق می‌افتاد (و چون شبیه‌سازهای ما
    حالت تاریک نداشتند، این‌جا هیچ‌وقت دیده نمی‌شد). این تابع آن فیلتر را
    صریحاً برای کل پنجرهٔ برنامه خاموش می‌کند."""
    if platform != "android":
        return
    try:
        from android import mActivity
        decor = mActivity.getWindow().getDecorView()
        decor.setForceDarkAllowed(False)
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(HERE, "fonts", "Vazirmatn-Regular.ttf")
FONT_BOLD = os.path.join(HERE, "fonts", "Vazirmatn-SemiBold.ttf")
LabelBase.register(name="VazirReg", fn_regular=FONT_REG)
LabelBase.register(name="VazirBold", fn_regular=FONT_BOLD)

# ---------------------------------------------------------------- رنگ‌ها (مثل نسخهٔ ویندوز)
NAVY = (0x16 / 255, 0x28 / 255, 0x4D / 255, 1)
ACCENT = (0x25 / 255, 0x63 / 255, 0xEB / 255, 1)
ACCENT_H = (0x1D / 255, 0x4E / 255, 0xD8 / 255, 1)
BG = (0xEA / 255, 0xF1 / 255, 0xFC / 255, 1)
CARD = (0xFF / 255, 0xFF / 255, 0xFF / 255, 1)
BORDER = (0xD3 / 255, 0xE2 / 255, 0xF8 / 255, 1)
TEXT = (0x1F / 255, 0x29 / 255, 0x37 / 255, 1)
MUTED = (0x6B / 255, 0x72 / 255, 0x80 / 255, 1)
GREEN = (0x16 / 255, 0xA3 / 255, 0x4A / 255, 1)
AMBER = (0xB4 / 255, 0x5B / 255, 0x09 / 255, 1)
RED = (0xDC / 255, 0x26 / 255, 0x26 / 255, 1)
WHITE = (1, 1, 1, 1)

Window.clearcolor = BG


def app_dir(*parts):
    """پوشهٔ دادهٔ برنامه (تنظیمات/خروجی)؛ روی اندروید همیشه بدون نیاز به دسترسی خاص قابل نوشتن است."""
    base = App.get_running_app().user_data_dir
    p = os.path.join(base, *parts)
    os.makedirs(p, exist_ok=True)
    return p


def cfg_file():
    return os.path.join(app_dir(), "rahkaran_import_tool.json")


def state_file():
    return os.path.join(app_dir(), "rahkaran_outlet_state.json")


def load_cfg():
    try:
        with open(cfg_file(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(d):
    cfg = load_cfg()
    cfg.update(d)
    try:
        with open(cfg_file(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


# ===================================================== محل ذخیرهٔ فایل‌های خروجی (اختیاری، غیر از پوشهٔ داخلیِ پیش‌فرض)
def get_output_tree_uri():
    return load_cfg().get("output_tree_uri") or ""


def set_output_tree_uri(uri_str, name=""):
    save_cfg({"output_tree_uri": uri_str or "", "output_tree_name": name or ""})


def get_output_tree_name():
    return load_cfg().get("output_tree_name") or ""


def pick_output_folder(on_done, on_fail):
    """پوشه‌ای را که کاربر برای ذخیرهٔ (همچنین) خروجی‌ها انتخاب می‌کند باز
    می‌کند (Storage Access Framework، ACTION_OPEN_DOCUMENT_TREE) و دسترسی آن
    را برای همیشه (تا وقتی برنامه نصب است) نگه می‌دارد. محتوای داخلیِ برنامه
    (app_dir) تغییری نمی‌کند و همیشه به‌عنوان نسخهٔ اصلی/مطمئن باقی می‌ماند؛
    این فقط یک کپیِ اضافه به پوشهٔ انتخابیِ کاربر است."""
    try:
        from android import activity, mActivity
        from jnius import autoclass
    except Exception as e:
        on_fail(f"{type(e).__name__}: {e}")
        return

    Intent = autoclass("android.content.Intent")
    RESULT_OK = -1

    _pick_request_seq[0] += 1
    request_code = _pick_request_seq[0]

    intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)

    listener_box = [None]

    def _on_result(req_code, result_code, data):
        if req_code != request_code:
            return
        try:
            activity.unbind(on_activity_result=listener_box[0])
        except Exception:
            pass
        if result_code != RESULT_OK or data is None:
            return
        try:
            uri = data.getData()
            if uri is None:
                return
            flags = (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            mActivity.getContentResolver().takePersistableUriPermission(uri, flags)
            DocumentFile = autoclass("androidx.documentfile.provider.DocumentFile")
            tree = DocumentFile.fromTreeUri(mActivity, uri)
            name = ""
            try:
                name = tree.getName() or ""
            except Exception:
                pass
            uri_str = uri.toString()
        except Exception as e:
            Clock.schedule_once(lambda dt, e=e: on_fail(f"{type(e).__name__}: {e}"))
            return
        Clock.schedule_once(lambda dt: on_done(uri_str, name))

    listener_box[0] = _on_result
    activity.bind(on_activity_result=_on_result)
    try:
        mActivity.startActivityForResult(intent, request_code)
    except Exception as e:
        try:
            activity.unbind(on_activity_result=_on_result)
        except Exception:
            pass
        on_fail(f"{type(e).__name__}: {e}")


def copy_files_to_output_tree(file_paths, log=None):
    """فایل‌های خروجیِ داخلی (که قبلاً با موفقیت در app_dir ساخته شده‌اند) را
    علاوه بر آن، در پوشهٔ خروجیِ انتخابیِ کاربر (اگر تنظیم شده باشد) هم کپی
    می‌کند. اگر پوشه‌ای تنظیم نشده یا دسترسی آن (مثلاً بعد از حذف/جابه‌جایی
    پوشه توسط کاربر) دیگر معتبر نباشد، بی‌صدا نادیده گرفته می‌شود — نسخهٔ
    داخلی (app_dir) که همیشه معتبر است هرگز تحت تأثیر قرار نمی‌گیرد."""
    uri_str = get_output_tree_uri()
    if not uri_str:
        return
    try:
        from android import mActivity
        from jnius import autoclass

        Uri = autoclass("android.net.Uri")
        DocumentFile = autoclass("androidx.documentfile.provider.DocumentFile")
        FileInputStream = autoclass("java.io.FileInputStream")

        tree_uri = Uri.parse(uri_str)
        tree = DocumentFile.fromTreeUri(mActivity, tree_uri)
        if tree is None or not tree.canWrite():
            if log:
                log("⚠ پوشهٔ انتخابی برای ذخیرهٔ خروجی دیگر در دسترس نیست؛ فقط نسخهٔ داخلی ذخیره شد.")
            return
        resolver = mActivity.getContentResolver()
        for path in file_paths:
            fname = os.path.basename(path)
            try:
                existing = tree.findFile(fname)
                if existing is not None:
                    existing.delete()
                mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                        if fname.lower().endswith(".xlsx") else "application/octet-stream")
                doc = tree.createFile(mime, fname)
                out_stream = resolver.openOutputStream(doc.getUri())
                in_stream = FileInputStream(path)
                buf = bytearray(65536)
                try:
                    while True:
                        n = in_stream.read(buf)
                        if n == -1:
                            break
                        out_stream.write(buf, 0, n)
                    out_stream.flush()
                finally:
                    out_stream.close()
                    in_stream.close()
            except Exception as e:
                if log:
                    log(f"⚠ کپی «{fname}» در پوشهٔ انتخابی ناموفق بود: {type(e).__name__}: {e}")
        if log:
            log(f"📁 فایل‌ها همچنین در پوشهٔ انتخابیِ شما («{get_output_tree_name() or uri_str}») کپی شدند.")
    except Exception as e:
        if log:
            log(f"⚠ کپی به پوشهٔ انتخابی ناموفق بود: {type(e).__name__}: {e}")


def fmt(n):
    try:
        return f"{int(n):,}"
    except Exception:
        return str(n)


# ================================================================== ابزارک‌های پایه (راست‌به‌چپ)
class RLabel(Label):
    """برچسب فارسی راست‌چین با شکل‌دهی/ترتیب درست حروف."""
    text_fa = StringProperty("")

    def __init__(self, bold=False, color=TEXT, size_sp=14, halign="right", **kw):
        super().__init__(**kw)
        self.font_name = "VazirBold" if bold else "VazirReg"
        self.color = color
        self.font_size = sp(size_sp)
        self.halign = halign
        self.valign = kw.get("valign", "middle")
        self.bind(size=self._retrack, text_fa=self._update)
        self._update()

    def _retrack(self, *a):
        self.text_size = (self.width, None if self.size_hint_y else self.height)

    def _update(self, *a):
        self.text = rtl(self.text_fa)


class RWrapLabel(RLabel):
    """برچسبی که عرض‌دار می‌شود و اگر لازم باشد به چند خط می‌شکند (برای راهنماها)."""

    def _retrack(self, *a):
        self.text_size = (self.width, None)
        self.texture_update()
        self.height = self.texture_size[1] + dp(4)


class RButton(Button):
    """دکمهٔ گردگوشه با رنگ قابل تنظیم (مثل Btn نسخهٔ ویندوز)."""
    bg_color = ListProperty(ACCENT)

    def __init__(self, text_fa="", bold=True, size_sp=14, bg=ACCENT, fg=WHITE, **kw):
        kw.setdefault("height", dp(48))
        super().__init__(text="", background_normal="", background_down="", background_color=(0, 0, 0, 0), **kw)
        self.font_name = "VazirBold" if bold else "VazirReg"
        self.font_size = sp(size_sp)
        self.color = fg
        self.bg_color = bg
        self._text_fa = text_fa
        self.text = rtl(text_fa)
        with self.canvas.before:
            self._c = Color(*self.bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._redraw, size=self._redraw, bg_color=self._redraw,
                  disabled=self._redraw, state=self._redraw)

    def set_text(self, text_fa):
        self._text_fa = text_fa
        self.text = rtl(text_fa)

    def _redraw(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size
        c = self.bg_color
        if self.disabled:
            c = (c[0], c[1], c[2], 0.45)
        elif self.state == "down":
            # بازخورد لمسی: کمی تیره‌تر وقتی دکمه فشرده شده
            c = (c[0] * 0.82, c[1] * 0.82, c[2] * 0.82, c[3])
        self._c.rgba = c


class Card(BoxLayout):
    """جعبهٔ سفید گردگوشه با حاشیهٔ کم‌رنگ."""

    def __init__(self, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", (dp(14), dp(10)))
        kw.setdefault("spacing", dp(6))
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.bind(minimum_height=self.setter("height"))
        with self.canvas.before:
            Color(*BORDER)
            self._border = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            self._bg_color = Color(*CARD)
            self._bg = RoundedRectangle(pos=(self.pos[0] + 1.5, self.pos[1] + 1.5),
                                        size=(self.size[0] - 3, self.size[1] - 3), radius=[dp(13)])
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *a):
        self._border.pos = self.pos
        self._border.size = self.size
        self._bg.pos = (self.pos[0] + 1.5, self.pos[1] + 1.5)
        self._bg.size = (self.size[0] - 3, self.size[1] - 3)
        color = CARD
        if getattr(self, "state", "normal") == "down":
            # بازخورد لمسی برای CardButton: کمی روشن‌تر/آبی‌رنگ وقتی فشرده شده
            color = (0.90, 0.94, 1, 1)
        self._bg_color.rgba = color


class CardButton(ButtonBehavior, Card):
    """مثل Card ولی کل جعبه (نه فقط نیمی از آن) قابل‌کلیک است."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(state=self._redraw)


def show_popup(title_fa, msg_fa):
    box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
    box.add_widget(RWrapLabel(text_fa=msg_fa, size_hint_y=None))
    btn = RButton(text_fa="باشه", size_hint_y=None, height=dp(44))
    box.add_widget(btn)
    pop = Popup(title=rtl(title_fa), title_font="VazirBold", title_color=NAVY, content=box,
                size_hint=(0.88, None), height=dp(220),
                background="", background_color=BG, separator_color=ACCENT)
    btn.bind(on_release=lambda *a: pop.dismiss())
    pop.open()


def warn(msg_fa):
    show_popup("هشدار", msg_fa)


# ================================================================== انتخاب فایل
_plyer_downloads_patched = False


def _copy_content_uri_to_cache(uri):
    """هر محتوای content:// را (صرف‌نظر از ارائه‌دهنده: دانلودها، درایو، حافظهٔ
    داخلی و ...) مستقیماً از طریق ContentResolver در یک فایل موقتِ داخل
    حافظهٔ خودِ برنامه کپی می‌کند. برخلاف روش قدیمی پلایر (که سعی می‌کند مسیر
    واقعی فایل را روی دیسک حدس بزند)، این روش به قالب شناسهٔ سند وابسته نیست
    و همیشه کار می‌کند."""
    import os
    import time
    from android import mActivity
    from jnius import autoclass

    resolver = mActivity.getContentResolver()
    name = "selected_file.xlsx"
    try:
        cursor = resolver.query(uri, None, None, None, None)
        if cursor is not None:
            if cursor.moveToFirst():
                idx = cursor.getColumnIndex("_display_name")
                if idx >= 0:
                    n = cursor.getString(idx)
                    if n:
                        name = n
            cursor.close()
    except Exception:
        pass

    in_stream = resolver.openInputStream(uri)
    BufferedInputStream = autoclass("java.io.BufferedInputStream")
    FileOutputStream = autoclass("java.io.FileOutputStream")
    bis = BufferedInputStream(in_stream)
    cache_dir = mActivity.getCacheDir().getAbsolutePath()
    dest = os.path.join(cache_dir, "picked_%d_%s" % (int(time.time() * 1000), name))
    fos = FileOutputStream(dest)
    buf = bytearray(65536)
    try:
        while True:
            n = bis.read(buf)
            if n == -1:
                break
            fos.write(buf, 0, n)
        fos.flush()
    finally:
        fos.close()
        bis.close()
    return dest


def _query_display_name(uri, default=""):
    """فقط نام نمایشیِ فایل را (بدون خواندن محتوا) از ContentResolver می‌گیرد؛
    برای بررسیِ سریعِ پسوند قبل از کپیِ کامل فایل استفاده می‌شود."""
    from android import mActivity

    name = default
    try:
        resolver = mActivity.getContentResolver()
        cursor = resolver.query(uri, None, None, None, None)
        if cursor is not None:
            if cursor.moveToFirst():
                idx = cursor.getColumnIndex("_display_name")
                if idx >= 0:
                    n = cursor.getString(idx)
                    if n:
                        name = n
            cursor.close()
    except Exception:
        pass
    return name


_ALLOWED_EXTS = (".xlsx", ".xls")


def _patch_plyer_downloads_handler():
    """اصلاح یک باگ شناخته‌شده و رفع‌نشدهٔ کتابخانهٔ plyer: هنگام انتخاب فایل از
    میانبر «Downloads» در انتخاب‌گر فایل اندروید (نسخه‌های جدید)، شناسهٔ سند
    به‌شکل چیزی مثل «msf:11» برمی‌گردد که با فرض عددی‌بودن در plyer جور
    درنمی‌آید و باعث شکست کامل انتخاب فایل (و برگشت‌نخوردن مسیر به برنامه)
    می‌شود. این تابع آن متد را با نسخه‌ای جایگزین می‌کند که ابتدا روش اصلی
    plyer را امتحان می‌کند و در صورت شکست، محتوای فایل را مستقیماً کپی می‌کند."""
    global _plyer_downloads_patched
    if _plyer_downloads_patched:
        return
    try:
        from plyer.platforms.android.filechooser import AndroidFileChooser
    except Exception:
        return

    _orig = AndroidFileChooser._handle_downloads_documents

    def _patched(uri):
        try:
            p = _orig(uri)
            if p:
                return p
        except Exception:
            pass
        # قبلاً اینجا مستقیماً _copy_content_uri_to_cache(uri) را روی ترد اصلی
        # (UI) اجرا می‌کردیم: این تابع از onActivityResult (یعنی خودِ ترد
        # اصلی) صدا زده می‌شود، و کپیِ یک فایل واقعی (مثلاً چند مگابایتی) از
        # طریق ContentResolver می‌تواند روی گوشی‌های واقعی (برخلاف
        # امولاتورهای تست) چند ده ثانیه طول بکشد. در این مدت کل رابط کاربری
        # قفل می‌شود؛ در گوشی‌های واقعی این دقیقاً همان چیزی بود که کاربر
        # می‌دید: صفحه‌ای خاکستری/خراب و درنهایت بسته‌شدن برنامه (که سیستم‌عامل
        # برنامهٔ بی‌پاسخ را می‌بندد). برای رفع این مشکل، فقط نشانی content://
        # را برمی‌گردانیم؛ کپیِ واقعی در FileStep._set_path_cb و روی یک ترد
        # جداگانه (نه ترد اصلی) انجام می‌شود.
        try:
            return "pending-copy://" + uri.toString()
        except Exception:
            return _copy_content_uri_to_cache(uri)

    AndroidFileChooser._handle_downloads_documents = staticmethod(_patched)
    _plyer_downloads_patched = True


_pick_request_seq = [0x4000]


def _pick_file_native_android(on_path, on_fail):
    """انتخاب‌گر فایل اندروید را مستقیم و بدون واسطهٔ plyer باز می‌کند.

    چرا: اصلاحِ قبلی (رفع باگ فریز/کرش) فقط یک مسیرِ خاصِ داخلیِ plyer
    (میان‌بر «Downloads») را اصلاح می‌کرد. بعد از آن اصلاح، کاربر دوباره
    همان مشکل را گزارش کرد؛ یعنی احتمالاً هر مسیر دیگری که برای رسیدن به
    فایل طی می‌شود (مثلاً انتخاب از تب «Recent»، درایو ابری، یا هر
    ارائه‌دهندهٔ سندِ دیگر) از متدِ داخلیِ دیگری در plyer عبور می‌کند که ما
    اصلاح نکرده بودیم و همچنان می‌تواند کاری کُند و مسدودکننده را روی ترد
    اصلی (UI) انجام دهد. برای بستن کامل این راه، دیگر هیچ بخشی از منطقِ
    داخلیِ plyer برای باز کردن/خواندن فایل استفاده نمی‌شود: خودمان
    انتخاب‌گر اندروید (Storage Access Framework) را باز می‌کنیم و خودمان
    onActivityResult را می‌گیریم. در این تابعِ ما، بلافاصله بعد از گرفتن
    نشانی (URI) انتخاب‌شده برمی‌گردیم (بدون هیچ کار دیگری روی ترد اصلی)؛
    خواندن/کپیِ واقعیِ محتوای فایل همیشه روی یک ترد جداگانه انجام می‌شود،
    صرف‌نظر از این‌که فایل از کدام پوشه/ارائه‌دهنده انتخاب شده باشد."""
    from android import activity, mActivity
    from jnius import autoclass

    Intent = autoclass("android.content.Intent")
    RESULT_OK = -1

    _pick_request_seq[0] += 1
    request_code = _pick_request_seq[0]

    intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    intent.setType("*/*")

    listener_box = [None]

    def _on_result(req_code, result_code, data):
        if req_code != request_code:
            return
        try:
            activity.unbind(on_activity_result=listener_box[0])
        except Exception:
            pass
        if result_code != RESULT_OK or data is None:
            return
        try:
            uri = data.getData()
        except Exception as e:
            Clock.schedule_once(lambda dt: on_fail(f"{type(e).__name__}: {e}"))
            return
        if uri is None:
            return

        def work():
            name = _query_display_name(uri, default="")
            if name and not name.lower().endswith(_ALLOWED_EXTS):
                Clock.schedule_once(lambda dt: on_fail(
                    "فقط فایل اکسل (با پسوند xlsx. یا xls.) قابل انتخاب است.\n"
                    "فایل انتخابی شما: " + name))
                return
            try:
                dest = _copy_content_uri_to_cache(uri)
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                Clock.schedule_once(lambda dt: on_fail(msg))
                return
            if not dest.lower().endswith(_ALLOWED_EXTS):
                Clock.schedule_once(lambda dt: on_fail(
                    "فقط فایل اکسل (با پسوند xlsx. یا xls.) قابل انتخاب است."))
                return
            Clock.schedule_once(lambda dt: on_path(dest))

        threading.Thread(target=work, daemon=True).start()

    listener_box[0] = _on_result
    activity.bind(on_activity_result=_on_result)
    mActivity.startActivityForResult(intent, request_code)


def pick_file(on_path, title_fa="انتخاب فایل اکسل"):
    def _fix_scroll(dt=None):
        app = App.get_running_app()
        if app is not None and hasattr(app, "_fix_scroll_now"):
            app._fix_scroll_now()

    def _kick(dt=None):
        app = App.get_running_app()
        if app is not None and hasattr(app, "_kick_redraw"):
            app._kick_redraw()

    def _after_pick(dt=None):
        # برگشتن از انتخاب‌گر فایل اندروید سرفیس GL را دوباره می‌سازد و می‌تواند
        # موقعیت اسکرول صفحه را به‌هم بزند یا باعث شود صفحه کاملاً سیاه بماند؛
        # صرف‌نظر از موفق یا ناموفق بودن انتخاب، هر دو را اصلاح می‌کنیم.
        Clock.schedule_once(_fix_scroll, 0)
        Clock.schedule_once(_fix_scroll, 0.3)
        Clock.schedule_once(_fix_scroll, 1.0)
        Clock.schedule_once(_kick, 0)
        Clock.schedule_once(_kick, 0.3)
        Clock.schedule_once(_kick, 1.0)

    def _on_path(path):
        _after_pick()
        on_path(path)

    def _on_fail(msg):
        _after_pick()
        warn("خواندن فایل انتخابی با خطا مواجه شد:\n" + msg +
             "\nلطفاً دوباره تلاش کنید (یا فایل را از پوشهٔ دیگری انتخاب کنید).")

    try:
        _pick_file_native_android(_on_path, _on_fail)
        return
    except Exception:
        pass

    # این مسیر فقط برای زمانی است که ماژول android در دسترس نباشد (مثلاً
    # اجرای آزمایشی روی دسکتاپ، نه خودِ اپ اندروید واقعی).
    try:
        from plyer import filechooser
    except Exception as e:
        warn(f"امکان بازکردن انتخاب‌گر فایل نیست: {e}")
        return

    _patch_plyer_downloads_handler()

    def cb(selection):
        _after_pick()
        if selection:
            Clock.schedule_once(lambda dt: on_path(selection[0]))

    try:
        filechooser.open_file(on_selection=cb, title=rtl(title_fa),
                               filters=[["Excel", "*.xlsx", "*.xls"]])
    except Exception as e:
        warn(f"خطا در بازکردن انتخاب‌گر فایل: {e}")


# ================================================================== ردیف «گام» (شبیه step() دسکتاپ)
class FileStep(Card):
    def __init__(self, num, title_fa, on_pick=None, hint_fa=None, extra_fa=None, picker_text="انتخاب فایل", **kw):
        super().__init__(**kw)
        self.path = ""
        head = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        badge = RLabel(text_fa=str(num), bold=True, color=WHITE, size_sp=12,
                       size_hint_x=None, width=dp(24), size_hint_y=None, height=dp(24), halign="center")
        with badge.canvas.before:
            Color(*ACCENT)
            badge._circ = RoundedRectangle(pos=badge.pos, size=(dp(24), dp(24)), radius=[dp(12)])
        badge.bind(pos=lambda *a: setattr(badge._circ, "pos", badge.pos))
        title_lbl = RWrapLabel(text_fa=title_fa, bold=True, color=NAVY, size_sp=13, size_hint_y=None)
        title_lbl.bind(height=lambda *a: setattr(head, "height", max(title_lbl.height, dp(24))))
        head.add_widget(title_lbl)
        head.add_widget(badge)
        self.add_widget(head)

        self.path_lbl = RLabel(text_fa="(فایلی انتخاب نشده)", color=MUTED, size_sp=11, size_hint_y=None, height=dp(22))
        self.add_widget(self.path_lbl)

        if on_pick is not None:
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
            btn = RButton(text_fa=picker_text, bg=(0.93, 0.95, 1, 1), fg=ACCENT, size_sp=13)
            btn.bind(on_release=lambda *a: pick_file(self._set_path_cb(on_pick)))
            row.add_widget(btn)
            self.add_widget(row)

        if extra_fa is not None:
            self.extra_lbl = RLabel(text_fa=extra_fa, color=MUTED, size_sp=11, size_hint_y=None, height=dp(20))
            self.add_widget(self.extra_lbl)
        else:
            self.extra_lbl = None

        if hint_fa:
            h = RWrapLabel(text_fa=hint_fa, color=MUTED, size_sp=10.5, size_hint_y=None)
            self.add_widget(h)

    def _set_path_cb(self, on_pick):
        def _(path):
            if path.startswith("pending-copy://"):
                # فایل از طریق میان‌بر «Downloads» انتخاب شده و هنوز واقعاً
                # خوانده/کپی نشده (نگاه کنید به _patch_plyer_downloads_handler).
                # این کار را اینجا، روی یک ترد جداگانه، انجام می‌دهیم تا برای
                # فایل‌های بزرگِ واقعی رابط کاربری قفل یا خراب نشود.
                uri_str = path[len("pending-copy://"):]
                self.path_lbl.text_fa = "در حال آماده‌سازی فایل… لطفاً صبر کنید"

                def work():
                    try:
                        from jnius import autoclass
                        Uri = autoclass("android.net.Uri")
                        uri = Uri.parse(uri_str)
                        real_path = _copy_content_uri_to_cache(uri)
                        Clock.schedule_once(lambda dt: _done(real_path))
                    except Exception as e:
                        msg = f"{type(e).__name__}: {e}"
                        Clock.schedule_once(lambda dt: _err(msg))

                def _done(real_path):
                    self.path = real_path
                    self.path_lbl.text_fa = os.path.basename(real_path)
                    on_pick(real_path)

                def _err(msg):
                    self.path_lbl.text_fa = "(فایلی انتخاب نشده)"
                    warn("خواندن فایل انتخابی با خطا مواجه شد:\n" + msg +
                         "\nلطفاً دوباره تلاش کنید (یا فایل را از پوشهٔ دیگری انتخاب کنید).")

                threading.Thread(target=work, daemon=True).start()
                return
            self.path = path
            self.path_lbl.text_fa = os.path.basename(path)
            on_pick(path)
        return _

    def set_extra(self, text_fa):
        if self.extra_lbl:
            self.extra_lbl.text_fa = text_fa


class TitledEntry(Card):
    """ردیف ورودی متنی (مثل «عنوان گروه‌بندی» یا «سقف ردیف»)."""

    def __init__(self, title_fa, hint_fa=None, numeric=False, **kw):
        super().__init__(**kw)
        self.add_widget(RLabel(text_fa=title_fa, bold=True, color=NAVY, size_sp=13))
        self.input = TextInput(multiline=False, size_hint_y=None, height=dp(46), font_size=sp(13),
                                halign="right", input_filter=("int" if numeric else None),
                                background_color=(0.97, 0.98, 1, 1), foreground_color=TEXT,
                                cursor_color=ACCENT, padding=[dp(10), dp(10), dp(10), dp(10)])
        self.add_widget(self.input)
        if hint_fa:
            self.add_widget(RWrapLabel(text_fa=hint_fa, color=MUTED, size_sp=10.5, size_hint_y=None))

    @property
    def value(self):
        return self.input.text.strip()


class CheckRow(Card):
    def __init__(self, label_fa, **kw):
        super().__init__(orientation="horizontal", **kw)
        self.height = dp(50)
        self.cb = CheckBox(size_hint_x=None, width=dp(36))
        self.add_widget(RLabel(text_fa=label_fa, color=TEXT, size_sp=12))
        self.add_widget(self.cb)

    @property
    def active(self):
        return self.cb.active


class StatBox(Card):
    def __init__(self, title_fa, **kw):
        kw.setdefault("size_hint_x", 1)
        super().__init__(**kw)
        self.height = dp(60)
        self.value_lbl = RLabel(text_fa="—", bold=True, color=NAVY, size_sp=15, halign="center")
        self.add_widget(self.value_lbl)
        self.add_widget(RLabel(text_fa=title_fa, color=MUTED, size_sp=9.5, halign="center"))

    def set(self, text):
        self.value_lbl.text_fa = str(text)


# ================================================================== صفحهٔ پایهٔ هر بخش
class SectionScreen(Screen):
    def __init__(self, app_ref, title_fa, **kw):
        super().__init__(**kw)
        self.app_ref = app_ref
        root = BoxLayout(orientation="vertical")
        self.add_widget(root)

        # ------- سرتیتر
        header = BoxLayout(size_hint_y=None, height=dp(64), padding=(dp(14), dp(8)))
        with header.canvas.before:
            Color(*NAVY)
            header._bg = RoundedRectangle(pos=header.pos, size=header.size, radius=[0, 0, dp(18), dp(18)])
        header.bind(pos=lambda *a: setattr(header._bg, "pos", header.pos),
                    size=lambda *a: setattr(header._bg, "size", header.size))
        back = RButton(text_fa="بازگشت", bg=(1, 1, 1, 0.12), fg=WHITE, size_sp=12, size_hint_x=None,
                       width=dp(80), height=dp(48))
        back.bind(on_release=lambda *a: self.go_home())
        # دکمهٔ «تازه‌سازی نمایش»: راه فرار دستی و همیشه در دسترس، برای حالت
        # نادری که صفحه بعد از برگشت از انتخاب‌گر فایل خالی/سفید بماند و
        # اصلاح خودکار (در App.on_resume) کافی نباشد — با یک لمس صفحه را
        # مجبور به رسم دوبارهٔ کامل می‌کند، بدون از دست رفتن هیچ انتخابی.
        refresh_btn = RButton(text_fa="تازه", bg=(1, 1, 1, 0.12), fg=WHITE, size_sp=10.5, size_hint_x=None,
                              width=dp(50), height=dp(48))
        refresh_btn.bind(on_release=lambda *a: self._manual_refresh())
        title_lbl = RLabel(text_fa=title_fa, bold=True, color=WHITE, size_sp=13,
                           size_hint_y=None, height=dp(64), shorten=True, shorten_from="right")
        header.add_widget(title_lbl)
        header.add_widget(refresh_btn)
        header.add_widget(back)
        root.add_widget(header)

        # ------- بدنهٔ قابل‌اسکرول
        scroll = ScrollView()
        self.body = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                               padding=(dp(14), dp(14), dp(14), dp(10)))
        self.body.bind(minimum_height=self.body.setter("height"))
        scroll.add_widget(self.body)
        root.add_widget(scroll)
        # رفع همان مشکل اسکرول‌ویو که در HomeScreen توضیح داده شد؛ بدنه این صفحه
        # هم بعداً توسط _build_body پر میشود، پس باید بعد از آن هم scroll_y را تنظیم کنیم.
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0)
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0.3)
        self._main_scroll = scroll

        # ------- نوار پایین: اجرا + پیشرفت + لاگ
        bottom = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(176),
                            padding=(dp(14), dp(6)), spacing=dp(6))
        self.progress_lbl = RLabel(text_fa="", color=AMBER, size_sp=11, size_hint_y=None, height=dp(18),
                                   halign="center")
        self.run_btn = RButton(text_fa="ساخت خروجی", bold=True, size_sp=15, size_hint_y=None, height=dp(54))
        self.run_btn.bind(on_release=lambda *a: self.on_start())
        log_card = Card(size_hint_y=None, height=dp(78))
        log_scroll = ScrollView(size_hint_y=None, height=dp(60))
        self.log_lbl = RWrapLabel(text_fa="", color=TEXT, size_sp=10.5, size_hint_y=None, halign="right")
        log_scroll.add_widget(self.log_lbl)
        log_card.add_widget(log_scroll)
        bottom.add_widget(self.progress_lbl)
        bottom.add_widget(self.run_btn)
        bottom.add_widget(log_card)
        root.add_widget(bottom)

        self.stats = {}
        self._build_body()
        # بدنه الان توسط _build_body پر شده؛ یک بار دیگر هم scroll_y را در فریم بعدی
        # تنظیم میکنیم تا مطمئن شویم محتوای تازه‌اضافه‌شده قابل مشاهده است.
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0)
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0.3)

    # زیرکلاس‌ها این را پر می‌کنند
    def _build_body(self):
        raise NotImplementedError

    def _manual_refresh(self):
        _disable_force_dark()
        app = App.get_running_app()
        if app is not None:
            if hasattr(app, "_fix_scroll_now"):
                app._fix_scroll_now()
            if hasattr(app, "_kick_redraw"):
                app._kick_redraw()
        setattr(self._main_scroll, "scroll_y", 1)

    def on_start(self):
        raise NotImplementedError

    def on_done(self, res):
        pass

    def go_home(self):
        self.manager.transition = SlideTransition(direction="right")
        self.manager.current = "home"

    # ---------- کمکی‌های مشترک
    def make_stats_row(self, items):
        row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(8))
        for key, title_fa in items:
            box = StatBox(title_fa)
            self.stats[key] = box
            row.add_widget(box)
        self.body.add_widget(row)

    def _reset_stats(self):
        for b in self.stats.values():
            b.set("…")

    def _log_clear(self):
        self._log_lines = []
        self.log_lbl.text_fa = ""

    def _log(self, msg):
        self._log_lines = getattr(self, "_log_lines", [])
        self._log_lines.append(msg)
        self.log_lbl.text_fa = "\n".join(self._log_lines[-200:])

    def launch(self, fn):
        self._log_clear()
        self._reset_stats()
        self.run_btn.disabled = True
        self.progress_lbl.text_fa = "در حال پردازش… کمی صبر کنید"

        def work():
            try:
                res = fn(lambda m: Clock.schedule_once(lambda dt, m=m: self._log(m)))
                Clock.schedule_once(lambda dt: self._finish(res))
            except Exception as e:
                traceback.print_exc()
                msg = f"{type(e).__name__}: {e}"
                Clock.schedule_once(lambda dt: self._fail(msg))

        threading.Thread(target=work, daemon=True).start()

    def _finish(self, res):
        self.run_btn.disabled = False
        self.progress_lbl.text_fa = ""
        self._log("")
        self._log("✔ پایان؛ خروجی با موفقیت ساخته شد.")
        self._log(f"مسیر ذخیره: {self.out_dir}")
        # نسخهٔ داخلی (همیشه معتبر) بالا قبلاً با موفقیت ساخته شده؛ اگر کاربر
        # پوشهٔ دیگری هم برای خروجی تنظیم کرده باشد، یک کپیِ اضافه از همان
        # فایل‌ها آنجا هم گذاشته می‌شود (بدون تأثیر بر نسخهٔ داخلی در صورت خطا).
        if get_output_tree_uri():
            try:
                paths = [os.path.join(self.out_dir, f) for f in os.listdir(self.out_dir)
                         if f.lower().endswith((".xlsx", ".xls"))]
            except Exception:
                paths = []
            if paths:
                def _copy_work():
                    copy_files_to_output_tree(
                        paths, log=lambda m: Clock.schedule_once(lambda dt, m=m: self._log(m)))
                threading.Thread(target=_copy_work, daemon=True).start()
        self.on_done(res)

    def _fail(self, msg):
        self.run_btn.disabled = False
        self.progress_lbl.text_fa = ""
        self._reset_stats()
        self._log("✘ خطا: " + msg)
        show_popup("خطا", "پردازش با خطا متوقف شد:\n" + msg)


# ================================================================== بخش ۱: اعلامیه قیمت
class ManualPricePopup(Popup):
    def __init__(self, manual_dict, on_change, **kw):
        self.manual = manual_dict
        self.on_change = on_change
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        content.add_widget(RWrapLabel(
            text_fa="برای مدلی که چند کالا در لیست‌دیتا دارد و همه یک قیمت‌اند. قیمت را با مالیات یا بدون "
                    "مالیات بنویسید؛ دیگری خودکار محاسبه می‌شود. مبنای خروجی همیشه «فی» (بدون مالیات) است.",
            color=MUTED, size_sp=10.5, size_hint_y=None))

        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.e_model = TextInput(hint_text="کد مدل", multiline=False, halign="center", font_size=sp(12))
        self.e_tax = TextInput(hint_text="قیمت با مالیات", multiline=False, halign="center", font_size=sp(12))
        self.e_base = TextInput(hint_text="فی (بدون مالیات)", multiline=False, halign="center", font_size=sp(12))
        for w in (self.e_base, self.e_tax, self.e_model):
            row.add_widget(w)
        content.add_widget(row)
        self.e_tax.bind(text=lambda *a: self._calc("tax"))
        self.e_base.bind(text=lambda *a: self._calc("base"))
        self._last = None
        self._lock = False

        self.err_lbl = RLabel(text_fa="", color=RED, size_sp=10.5, size_hint_y=None, height=dp(18))
        add_btn = RButton(text_fa="افزودن", size_hint_y=None, height=dp(48))
        add_btn.bind(on_release=lambda *a: self._add())
        content.add_widget(add_btn)
        content.add_widget(self.err_lbl)

        self.list_lbl = RWrapLabel(text_fa="(هنوز موردی اضافه نشده)", color=TEXT, size_sp=11, size_hint_y=None)
        list_scroll = ScrollView(size_hint_y=None, height=dp(180))
        list_scroll.add_widget(self.list_lbl)
        content.add_widget(list_scroll)

        clear_btn = RButton(text_fa="پاک کردن همه", bg=(0.9, 0.3, 0.3, 1), size_hint_y=None, height=dp(46))
        clear_btn.bind(on_release=lambda *a: self._clear())
        done_btn = RButton(text_fa="تأیید و بستن", size_hint_y=None, height=dp(48))
        done_btn.bind(on_release=lambda *a: self.dismiss())
        content.add_widget(clear_btn)
        content.add_widget(done_btn)

        super().__init__(title=rtl("قیمت دستی مدل کالا"), title_font="VazirBold", title_color=NAVY,
                          content=content, size_hint=(0.92, 0.92),
                          background="", background_color=BG, separator_color=ACCENT, **kw)
        self._refresh()

    def _calc(self, src):
        if self._lock:
            return
        self._last = src
        val = core.parse_number(self.e_tax.text if src == "tax" else self.e_base.text)
        other = self.e_base if src == "tax" else self.e_tax
        self._lock = True
        if val is None or val <= 0:
            other.text = ""
        else:
            conv = core.base_price(val) if src == "tax" else core.tax_price(val)
            other.text = f"{conv:,.0f}".rstrip("0").rstrip(".") if conv != int(conv) else f"{int(conv):,}"
        self._lock = False

    def _add(self):
        if self._last is None:
            self.err_lbl.text_fa = "قیمت را در یکی از دو کادر قیمت بنویسید"
            return
        src_text = self.e_tax.text if self._last == "tax" else self.e_base.text
        try:
            model, base = core.parse_manual(self.e_model.text, src_text, with_tax=(self._last == "tax"))
        except ValueError as e:
            self.err_lbl.text_fa = str(e)
            return
        self.err_lbl.text_fa = ""
        if model in self.manual and abs(self.manual[model] - base) > 0.5:
            # این مدل قبلاً قیمت دیگری داشت و عدد تازه هم فرق محسوسی دارد —
            # معمولاً نشانهٔ تایپ اشتباه (مثلاً یک رقم صفر اضافه) است، نه یک
            # اصلاح عمدی؛ قبل از جایگزینی، از کاربر تأیید می‌گیریم.
            old = self.manual[model]

            def _confirm_replace():
                self.manual[model] = base
                self.e_model.text = self.e_tax.text = self.e_base.text = ""
                self._last = None
                self._refresh()

            self._ask_replace_confirm(model, old, base, _confirm_replace)
            return
        self.manual[model] = base
        self.e_model.text = self.e_tax.text = self.e_base.text = ""
        self._last = None
        self._refresh()

    def _ask_replace_confirm(self, model, old, new, on_yes):
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        box.add_widget(RWrapLabel(
            text_fa=f"برای مدل {model} قبلاً قیمتی با «فی {fmt(old)}» ثبت شده بود. "
                    f"عدد تازه «فی {fmt(new)}» با آن خیلی فرق دارد — اگر اشتباه تایپی نبوده، تأیید کنید.",
            size_sp=11, color=TEXT, size_hint_y=None))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        yes_btn = RButton(text_fa="بله، جایگزین شود", size_hint_y=None, height=dp(48))
        no_btn = RButton(text_fa="انصراف", bg=(0.9, 0.3, 0.3, 1), size_hint_y=None, height=dp(48))
        row.add_widget(no_btn)
        row.add_widget(yes_btn)
        box.add_widget(row)
        pop = Popup(title=rtl("بررسیِ تغییر قیمت"), title_font="VazirBold", title_color=NAVY, content=box,
                    size_hint=(0.88, None), height=dp(240),
                    background="", background_color=BG, separator_color=ACCENT)
        yes_btn.bind(on_release=lambda *a: (pop.dismiss(), on_yes()))
        no_btn.bind(on_release=lambda *a: pop.dismiss())
        pop.open()

    def _clear(self):
        self.manual.clear()
        self._refresh()

    def _refresh(self):
        if not self.manual:
            self.list_lbl.text_fa = "(هنوز موردی اضافه نشده)"
        else:
            lines = [f"{m} : فی {fmt(b)}   |   با مالیات {fmt(core.tax_price(b))}" for m, b in self.manual.items()]
            self.list_lbl.text_fa = "\n".join(lines)
        self.on_change(len(self.manual))

    def on_dismiss(self):
        self.on_change(len(self.manual))


class PriceScreen(SectionScreen):
    def __init__(self, app_ref, **kw):
        self.manual = {}
        super().__init__(app_ref, "ساخت خروجی اعلامیه قیمت", **kw)

    def _build_body(self):
        cfg = load_cfg()
        self.out_dir = app_dir("output", "price")
        self.list_path = cfg.get("list", "")
        self.price_path = cfg.get("price", "")

        self.s_list = FileStep(1, "اکسل لیست کالاها (ListData)", on_pick=self._set_list)
        self.body.add_widget(self.s_list)
        self.s_price = FileStep(2, "اکسل قیمت‌ها", on_pick=self._set_price,
                                 extra_fa="(قیمت دستی: اضافه نشده)")
        self.body.add_widget(self.s_price)
        manual_btn = RButton(text_fa="باز کردن «قیمت دستی»", bg=(1, 0.95, 0.85, 1), fg=(0.7, 0.4, 0, 1),
                             size_hint_y=None, height=dp(48))
        manual_btn.bind(on_release=lambda *a: self._open_manual())
        self.body.add_widget(manual_btn)

        self.max_entry = TitledEntry("سقف ردیف در هر فایل خروجی (حداکثر ۲۸٬۰۰۰ در راهکاران)", numeric=True)
        self.max_entry.input.text = str(cfg.get("max", core.MAX_ROWS_DEFAULT))
        self.body.add_widget(self.max_entry)

        self.only_cb = CheckRow("فقط کالاهای مدل‌های «قیمت دستی» در خروجی بیایند")
        self.body.add_widget(self.only_cb)

        self.make_stats_row([("files", "فایل خروجی"), ("unpriced", "بدون قیمت"), ("priced", "کالای قیمت‌دار")])

    def _set_list(self, p):
        self.list_path = p

    def _set_price(self, p):
        self.price_path = p

    def _open_manual(self):
        def on_change(n):
            self.s_price.set_extra(f"({n} مدل با قیمت دستی)" if n else "(قیمت دستی: اضافه نشده)")
        ManualPricePopup(self.manual, on_change).open()

    def on_start(self):
        if not self.list_path or not os.path.isfile(self.list_path):
            return warn("فایل ListData را انتخاب کنید.")
        if not self.price_path and not self.manual:
            return warn("اکسل قیمت‌ها را انتخاب کنید یا حداقل یک «قیمت دستی» وارد کنید.")
        if self.only_cb.active and not self.manual:
            return warn("برای حالت «فقط قیمت دستی» ابتدا حداقل یک مدل وارد کنید.")
        try:
            mx = int(self.max_entry.value.replace(",", "") or "0")
            if mx < 1:
                raise ValueError
        except ValueError:
            return warn("سقف تعداد ردیف باید یک عدد صحیح مثبت باشد.")
        save_cfg({"list": self.list_path, "price": self.price_path, "max": mx})
        manual, only = dict(self.manual), self.only_cb.active
        lp, pp, op = self.list_path, self.price_path, self.out_dir
        self.launch(lambda log: core.run(lp, pp, op, mx, log=log, manual=manual, only_manual=only))

    def on_done(self, res):
        self.stats["priced"].set(fmt(res["priced"]))
        self.stats["unpriced"].set(fmt(res["unpriced"]) if res["unpriced_file"] else "—")
        self.stats["files"].set(str(len(res["files"])))


# ================================================================== بخش ۲ و ۴: گروه‌بندی
class GroupBaseScreen(SectionScreen):
    PFX = "g"
    HEAD = "ساخت خروجی گروه‌بندی"
    PROMO = "اکسل درصد تخفیف‌ها (لیست پروموشن)"
    PROMO_HINT = None
    NAME_HINT_EX = "بلک فرای دی ۱۴۰۵"
    FIXED_MODE = False

    def __init__(self, app_ref, **kw):
        super().__init__(app_ref, self.HEAD, **kw)

    def _run(self, lp, pp, op, name, zero, log):
        if self.FIXED_MODE:
            return core.run_fixed(lp, pp, op, name, include_zero=zero, log=log)
        return core.run_grouping(lp, pp, op, name, include_zero=zero, log=log)

    def _build_body(self):
        cfg = load_cfg()
        P = self.PFX
        self.out_dir = app_dir("output", "fixed" if self.FIXED_MODE else "group")
        self.list_path = cfg.get(P + "_list", cfg.get("list", ""))
        self.promo_path = cfg.get(P + "_promo", "")

        self.s_list = FileStep(1, "اکسل لیست کالاها (ListData)", on_pick=lambda p: setattr(self, "list_path", p))
        self.body.add_widget(self.s_list)
        self.s_promo = FileStep(2, self.PROMO, on_pick=lambda p: setattr(self, "promo_path", p),
                                 hint_fa=self.PROMO_HINT)
        self.body.add_widget(self.s_promo)
        self.name_entry = TitledEntry("عنوان گروه‌بندی",
                                      hint_fa="این عنوان را خودتان تعیین می‌کنید؛ مثل: " + self.NAME_HINT_EX)
        self.body.add_widget(self.name_entry)
        self.zero_cb = CheckRow("کالاهای دارای ۰٪ تخفیف هم در خروجی بیایند (پیش‌فرض: نیایند)")
        self.body.add_widget(self.zero_cb)
        self.make_stats_row([("members", "کالا (عضو)"), ("groups", "گروه تخفیف"), ("zero", "۰٪ حذف‌شده")])

    def on_start(self):
        if not self.list_path or not os.path.isfile(self.list_path):
            return warn("فایل ListData را انتخاب کنید.")
        if not self.promo_path or not os.path.isfile(self.promo_path):
            return warn("فایل اکسل درصد تخفیف‌ها را انتخاب کنید.")
        name = self.name_entry.value
        if not name:
            return warn("عنوان گروه‌بندی را بنویسید.")
        save_cfg({self.PFX + "_list": self.list_path, self.PFX + "_promo": self.promo_path})
        zero = self.zero_cb.active
        lp, pp, op = self.list_path, self.promo_path, self.out_dir
        self.launch(lambda log: self._run(lp, pp, op, name, zero, log))

    def on_done(self, res):
        self.stats["members"].set(fmt(res["members"]))
        self.stats["groups"].set(str(res["groups"]))
        self.stats["zero"].set(fmt(res["zero_skipped"]))


class GroupScreen(GroupBaseScreen):
    PFX = "g"
    HEAD = "ساخت خروجی گروه‌بندی محصولات حراج رنگی"
    PROMO = "اکسل درصد تخفیف‌ها (لیست پروموشن)"
    NAME_HINT_EX = "بلک فرای دی ۱۴۰۵"
    FIXED_MODE = False


class FixedScreen(GroupBaseScreen):
    PFX = "f"
    HEAD = "ساخت خروجی گروه‌بندی تخفیف ثابت"
    PROMO = "اکسل لیست تخفیف ثابت (مدل و درصد)"
    PROMO_HINT = "درصد روی مدل ۵ حرفی اعمال می‌شود؛ همهٔ رنگ‌ها و سایزهای آن مدل همان درصد را می‌گیرند."
    NAME_HINT_EX = "تخفیف ثابت بهمن ۱۴۰۵"
    FIXED_MODE = True


# ================================================================== بخش ۳: اوت‌لت
class OutletScreen(SectionScreen):
    def __init__(self, app_ref, **kw):
        super().__init__(app_ref, "ساخت خروجی گروه‌بندی محصولات اوت‌لت", **kw)

    def _build_body(self):
        cfg = load_cfg()
        self.out_dir = app_dir("output", "outlet")
        self.list_path = cfg.get("o_list", cfg.get("list", ""))
        self.pct_path = ""
        self.upd_path = ""
        self.p25_path = ""
        self.p40_path = ""
        self.mode = "build"

        # سوییچ حالت
        seg = Card(size_hint_y=None, height=dp(96))
        seg.add_widget(RLabel(text_fa="نوع کار را انتخاب کنید", color=MUTED, size_sp=10.5))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.btn_build = RButton(text_fa="ساخت از لیست درصد", bg=ACCENT, fg=WHITE, size_sp=11)
        self.btn_update = RButton(text_fa="آپدیت درصدهای اوت‌لت", bg=(1, 1, 1, 1), fg=TEXT, size_sp=11)
        self.btn_build.bind(on_release=lambda *a: self.set_mode("build"))
        self.btn_update.bind(on_release=lambda *a: self.set_mode("update"))
        row.add_widget(self.btn_build)
        row.add_widget(self.btn_update)
        seg.add_widget(row)
        self.body.add_widget(seg)

        self.s_list = FileStep(1, "اکسل لیست کالاها (لیست دیتا)", on_pick=lambda p: setattr(self, "list_path", p),
                               hint_fa="کالاهای اوت‌لت یعنی درجهٔ ۴ خودکار از همین لیست جدا می‌شوند.")
        self.body.add_widget(self.s_list)

        # حالت اول
        self.s_pct = FileStep(2, "اکسل درصدهای اوت‌لت", on_pick=lambda p: setattr(self, "pct_path", p),
                              hint_fa="کالای درجهٔ ۴ که در این لیست نباشد ۲۵٪ می‌گیرد.")
        self.body.add_widget(self.s_pct)

        # حالت دوم
        self.s_upd = FileStep(2, "لیست آپدیت (مدل-رنگ‌های ۴۰٪ یا خروجی قبلی همین برنامه)",
                              on_pick=lambda p: setattr(self, "upd_path", p),
                              hint_fa="هم لیست مدل-رنگ و هم فایل «گروه‌بندی اوت‌لت» ساخته‌شده با همین برنامه پذیرفته می‌شود.")
        self.s_p25 = FileStep(3, "اکسل گروه ۲۵٪ راهکاران (اختیاری)", on_pick=lambda p: setattr(self, "p25_path", p),
                             hint_fa="خروجی خود راهکاران؛ فقط «کد محصول» ۲۰ رقمی خوانده می‌شود.")
        self.s_p40 = FileStep(4, "اکسل گروه ۴۰٪ راهکاران (اختیاری)", on_pick=lambda p: setattr(self, "p40_path", p),
                             hint_fa="هر کدام را ندهید، از پایهٔ ذخیره‌شدهٔ اجرای قبلی همین برنامه استفاده می‌شود.")

        self.name_entry = TitledEntry("عنوان گروه‌بندی", hint_fa="این عنوان را خودتان تعیین می‌کنید؛ مثل: اوت‌لت آذر")
        self.body.add_widget(self.name_entry)
        self.make_stats_row([("members", "کالای اوت‌لت"), ("n40", "گروه ۴۰٪"),
                             ("n25", "گروه ۲۵٪"), ("added", "تازه به ۴۰٪ اضافه شد")])
        self.set_mode("build")

    def set_mode(self, mode):
        self.mode = mode
        for w in (self.s_pct, self.s_upd, self.s_p25, self.s_p40):
            if w.parent:
                self.body.remove_widget(w)
        idx = len(self.body.children) - 1  # بالای ردیف نام/آمار اضافه می‌شود؛ ساده: دوباره می‌سازیم با insert
        if mode == "build":
            self.btn_build.bg_color = ACCENT
            self.btn_build.color = WHITE
            self.btn_update.bg_color = WHITE
            self.btn_update.color = TEXT
            self.body.add_widget(self.s_pct, index=len(self.body.children) - 2)
        else:
            self.btn_build.bg_color = WHITE
            self.btn_build.color = TEXT
            self.btn_update.bg_color = ACCENT
            self.btn_update.color = WHITE
            n = len(self.body.children)
            self.body.add_widget(self.s_p40, index=n - 2)
            self.body.add_widget(self.s_p25, index=n - 1)
            self.body.add_widget(self.s_upd, index=n)

    def on_start(self):
        if not self.list_path or not os.path.isfile(self.list_path):
            return warn("فایل لیست‌دیتا را انتخاب کنید.")
        name = self.name_entry.value
        if self.mode == "build":
            if not self.pct_path or not os.path.isfile(self.pct_path):
                return warn("فایل اکسل درصدهای اوت‌لت را انتخاب کنید.")
        else:
            if not self.upd_path or not os.path.isfile(self.upd_path):
                return warn("فایل لیست آپدیت را انتخاب کنید.")
            for p, what in ((self.p25_path, "گروه ۲۵٪"), (self.p40_path, "گروه ۴۰٪")):
                if p and not os.path.isfile(p):
                    return warn(f"فایل اکسل {what} پیدا نشد؛ مسیر را اصلاح یا خالی کنید.")
        if not name:
            return warn("عنوان گروه‌بندی را بنویسید.")
        save_cfg({"o_list": self.list_path})
        lp, op = self.list_path, self.out_dir
        if self.mode == "build":
            pp = self.pct_path
            self.launch(lambda log: core.run_outlet(lp, pp, op, name, log=log))
        else:
            up, p25, p40 = self.upd_path, (self.p25_path or None), (self.p40_path or None)
            self.launch(lambda log: core.run_outlet_update(lp, up, op, name, p25_path=p25, p40_path=p40,
                                                            state_path=state_file(), log=log))

    def on_done(self, res):
        self.stats["members"].set(fmt(res["members"]))
        if "n40" in res:
            self.stats["n40"].set(fmt(res["n40"]))
            self.stats["n25"].set(fmt(res["n25"]))
            self.stats["added"].set(fmt(res["added"]))
        else:
            self.stats["n40"].set(fmt(res["counts"].get(40, 0)))
            self.stats["n25"].set(fmt(res["counts"].get(25, 0)))
            self.stats["added"].set("—")


# ================================================================== بخش ۵: موجودی فروشگاه
class StockScreen(SectionScreen):
    def __init__(self, app_ref, **kw):
        super().__init__(app_ref, "افزودن موجودی فروشگاه", **kw)

    def _build_body(self):
        cfg = load_cfg()
        self.out_dir = app_dir("output", "stock")
        self.stock_path = cfg.get("s_stock", "")
        self.sale_path = cfg.get("s_sale", "")

        self.s_stock = FileStep(1, "اکسل موجودی فروشگاه", on_pick=lambda p: setattr(self, "stock_path", p),
                                hint_fa="موجودی همهٔ سایزهای هر مدل و رنگ با هم جمع می‌شود.")
        self.body.add_widget(self.s_stock)
        self.s_sale = FileStep(2, "اکسل لیست اعلام‌شدهٔ حراج", on_pick=lambda p: setattr(self, "sale_path", p),
                               hint_fa="ستون «موجودی فروشگاه» بعد از ستون «مدل رنگ» اضافه می‌شود.")
        self.body.add_widget(self.s_sale)
        self.zero_cb = CheckRow("کالاهای بدون سابقهٔ موجودی، عدد صفر بگیرند")
        self.body.add_widget(self.zero_cb)
        self.make_stats_row([("hit", "ردیف دارای موجودی"), ("miss", "ردیف بدون سابقه"), ("total", "جمع موجودی")])

    def on_start(self):
        if not self.stock_path or not os.path.isfile(self.stock_path):
            return warn("فایل اکسل موجودی فروشگاه را انتخاب کنید.")
        if not self.sale_path or not os.path.isfile(self.sale_path):
            return warn("فایل اکسل لیست اعلام‌شدهٔ حراج را انتخاب کنید.")
        save_cfg({"s_stock": self.stock_path, "s_sale": self.sale_path})
        zero = self.zero_cb.active
        sp_, lp, op = self.stock_path, self.sale_path, self.out_dir
        self.launch(lambda log: core.run_stock(sp_, lp, op, na_as_zero=zero, log=log))

    def on_done(self, res):
        self.stats["hit"].set(fmt(res["hit"]))
        self.stats["miss"].set(fmt(res["miss"]))
        self.stats["total"].set(fmt(res["total_stock"]))


# ================================================================== صفحهٔ اصلی
SECTIONS = [
    ("price", "اعلامیه قیمت"),
    ("group", "گروه‌بندی محصولات حراج رنگی"),
    ("fixed", "گروه‌بندی تخفیف ثابت"),
    ("outlet", "گروه‌بندی محصولات اوت‌لت"),
    ("stock", "موجودی فروشگاه"),
]


class OutputFolderPopup(Popup):
    """تنظیم پوشه‌ای که کاربر خودش انتخاب می‌کند تا فایل‌های خروجی، علاوه بر
    محل همیشگی/داخلیِ برنامه (که همیشه کار می‌کند)، آنجا هم ذخیره شوند."""

    def __init__(self, **kw):
        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        content.add_widget(RWrapLabel(
            text_fa="فایل‌های خروجی همیشه داخل خودِ برنامه ذخیره می‌شوند (همیشه در دسترس است). "
                    "اگر اینجا یک پوشه انتخاب کنید، از این پس یک نسخهٔ اضافه از فایل‌های خروجی در همان "
                    "پوشه هم ذخیره می‌شود.",
            color=MUTED, size_sp=10.5, size_hint_y=None))
        self.cur_lbl = RWrapLabel(text_fa="", bold=True, color=TEXT, size_sp=12, size_hint_y=None)
        content.add_widget(self.cur_lbl)

        pick_btn = RButton(text_fa="انتخاب پوشه", size_hint_y=None, height=dp(50))
        pick_btn.bind(on_release=lambda *a: self._pick())
        content.add_widget(pick_btn)

        clear_btn = RButton(text_fa="بازگشت به پیش‌فرض (فقط داخل برنامه)", bg=(0.9, 0.3, 0.3, 1),
                             size_hint_y=None, height=dp(48))
        clear_btn.bind(on_release=lambda *a: self._clear())
        content.add_widget(clear_btn)

        close_btn = RButton(text_fa="بستن", size_hint_y=None, height=dp(46))
        close_btn.bind(on_release=lambda *a: self.dismiss())
        content.add_widget(close_btn)

        super().__init__(title=rtl("محل ذخیرهٔ فایل‌های خروجی"), title_font="VazirBold", title_color=NAVY,
                          content=content, size_hint=(0.9, 0.62),
                          background="", background_color=BG, separator_color=ACCENT, **kw)
        self._refresh()

    def _refresh(self):
        name = get_output_tree_name()
        self.cur_lbl.text_fa = ("پوشهٔ فعلی: " + name) if name else "پوشهٔ فعلی: (پیش‌فرض، فقط داخل برنامه)"

    def _pick(self):
        def done(uri_str, name):
            set_output_tree_uri(uri_str, name)
            self._refresh()
            show_popup("انجام شد", "از این پس، فایل‌های خروجی علاوه بر محل همیشگی، در پوشهٔ «" +
                       (name or "انتخابی") + "» هم ذخیره می‌شوند.")

        def fail(msg):
            warn("انتخاب پوشه با خطا مواجه شد:\n" + msg)

        pick_output_folder(done, fail)

    def _clear(self):
        set_output_tree_uri("", "")
        self._refresh()


class HomeScreen(Screen):
    def __init__(self, app_ref, **kw):
        super().__init__(**kw)
        self.app_ref = app_ref
        root = BoxLayout(orientation="vertical")
        self.add_widget(root)

        header = BoxLayout(size_hint_y=None, height=dp(96), padding=(dp(18), dp(10)), spacing=dp(12))
        with header.canvas.before:
            Color(*NAVY)
            header._bg = RoundedRectangle(pos=header.pos, size=header.size, radius=[0, 0, dp(22), dp(22)])
        header.bind(pos=lambda *a: setattr(header._bg, "pos", header.pos),
                    size=lambda *a: setattr(header._bg, "size", header.size))
        logo = Image(source=os.path.join(HERE, "assets", "logo_home.png"), size_hint_x=None, width=dp(60))
        tcol = BoxLayout(orientation="vertical")
        tcol.add_widget(RLabel(text_fa="ابزار ایمپورت راهکاران", bold=True, color=WHITE, size_sp=17))
        tcol.add_widget(RLabel(text_fa="سازمان چرم مشهد", color=(0.58, 0.77, 0.99, 1), size_sp=11))
        header.add_widget(tcol)
        header.add_widget(logo)
        root.add_widget(header)

        scroll = ScrollView()
        grid = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(14),
                          padding=(dp(16), dp(20), dp(16), dp(20)))
        grid.bind(minimum_height=grid.setter("height"))
        grid.add_widget(RLabel(text_fa="یکی از بخش‌ها را انتخاب کنید", color=MUTED, size_sp=12,
                               size_hint_y=None, height=dp(24), halign="center"))
        for key, title_fa in SECTIONS:
            card = CardButton(orientation="horizontal", size_hint_y=None, height=dp(72),
                               padding=(dp(18), dp(10)))
            card.bind(on_release=lambda inst, k=key: self.open_section(k))
            lbl = RLabel(text_fa=title_fa, bold=True, color=NAVY, size_sp=15, halign="center")
            card.add_widget(lbl)
            grid.add_widget(card)

        settings_btn = RButton(text_fa="📁 محل ذخیرهٔ فایل‌های خروجی", bg=(1, 1, 1, 1), fg=NAVY,
                                size_hint_y=None, height=dp(52))
        settings_btn.bind(on_release=lambda *a: OutputFolderPopup().open())
        grid.add_widget(settings_btn)

        scroll.add_widget(grid)
        root.add_widget(scroll)
        # ScrollView میتواند درست بعد از ساخت، چون ارتفاع واقعی grid با یک فریم تأخیر
        # محاسبه میشود (minimum_height)، در موقعیت اسکرول اشتباه بماند و محتوا نامرئی
        # به نظر برسد؛ با تنظیم صریح scroll_y در فریم بعدی این را رفع میکنیم.
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0)
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 1), 0.3)

    def open_section(self, key):
        self.manager.transition = SlideTransition(direction="left")
        self.manager.current = key


# ================================================================== برنامه
def _reset_scrollviews(widget):
    """همهٔ ScrollViewهای داخل این ویجت (و فرزندانش) را به بالا برمی‌گرداند.
    وقتی برنامه از یک اکتیویتی دیگر (مثلاً انتخاب‌گر فایل اندروید) برمی‌گردد،
    سرفیس GL از نو ساخته می‌شود و موقعیت اسکرول می‌تواند روی ناحیه‌ای خالی
    بماند و محتوای واقعاً موجود نامرئی به نظر برسد؛ این تابع آن را رفع می‌کند."""
    from kivy.uix.scrollview import ScrollView
    if isinstance(widget, ScrollView):
        widget.scroll_y = 1
    for c in list(widget.children):
        _reset_scrollviews(c)


class RahkaranApp(App):
    title = "ابزار ایمپورت راهکاران"

    def build(self):
        _disable_force_dark()
        self.icon = os.path.join(HERE, "assets", "icon.png")
        sm = ScreenManager()
        sm.add_widget(HomeScreen(self, name="home"))
        sm.add_widget(PriceScreen(self, name="price"))
        sm.add_widget(GroupScreen(self, name="group"))
        sm.add_widget(FixedScreen(self, name="fixed"))
        sm.add_widget(OutletScreen(self, name="outlet"))
        sm.add_widget(StockScreen(self, name="stock"))
        self.sm = sm
        return sm

    def _fix_scroll_now(self, dt=None):
        if hasattr(self, "sm"):
            _reset_scrollviews(self.sm)

    def _kick_redraw(self, dt=None):
        # باگ شناخته‌شدهٔ Kivy-on-Android: بعد از برگشت از یک اکتیویتی دیگر
        # (مثل انتخاب‌گر فایل)، گاهی GL draw context نامعتبر می‌ماند و صفحه
        # کاملاً سیاه باقی می‌ماند — حتی وقتی Clock/event loop پایتون کاملاً
        # زنده و فعال است (که با DEBUGLOG heartbeat تأیید شد؛ یعنی مشکل از
        # کار افتادن برنامه نیست). تنها راه‌حل شناخته‌شده در جامعهٔ Kivy این
        # است که درخت ویجت را واقعاً تغییر دهیم (نه فقط canvas.ask_update)
        # تا Kivy مجبور به صدور یک فریم واقعاً تازه شود.
        try:
            dummy = Widget(size=(1, 1), opacity=0)
            Window.add_widget(dummy)
            Clock.schedule_once(lambda dt2: Window.remove_widget(dummy), 0)
        except Exception:
            Logger.error("RahkaranApp: _kick_redraw failed:\n" + traceback.format_exc())
        try:
            # بعضی درایورهای گرافیکی اندروید (برخلاف رندرر نرم‌افزاریِ شبیه‌ساز) تغییر
            # یک ویجت کاملاً نامرئی را «بی‌اثر» تشخیص می‌دهند و از رسم دوبارهٔ واقعی صرف‌نظر
            # می‌کنند؛ برای اطمینان بیشتر، یک تغییر عددیِ واقعی (هرچند نامحسوس) هم در
            # شفافیت کل صفحه ایجاد می‌کنیم که قطعاً به‌عنوان تغییر پیکسلی شناسایی می‌شود.
            root_widget = self.root
            if root_widget is not None:
                orig = root_widget.opacity
                root_widget.opacity = max(0.0, orig - 0.01)
                Clock.schedule_once(lambda dt2: setattr(root_widget, "opacity", orig), 0)
        except Exception:
            Logger.error("RahkaranApp: _kick_redraw opacity-nudge failed:\n" + traceback.format_exc())

    def on_resume(self):
        # هر بار برنامه از یک اکتیویتی دیگر (مثلاً انتخاب‌گر فایل) برمی‌گردد
        _disable_force_dark()
        Clock.schedule_once(self._fix_scroll_now, 0)
        Clock.schedule_once(self._fix_scroll_now, 0.3)
        Clock.schedule_once(self._fix_scroll_now, 1.0)
        Clock.schedule_once(self._kick_redraw, 0)
        Clock.schedule_once(self._kick_redraw, 0.3)
        Clock.schedule_once(self._kick_redraw, 1.0)
        return True

    def on_start(self):
        # درخواست پرمیژن‌ها را اینجا (بعد از ساخته‌شدن کامل UI) انجام می‌دهیم،
        # نه در سطح ماژول؛ دلیل را در بالای فایل (کنار _request_storage_permissions) ببینید.
        Clock.schedule_once(lambda dt: _request_storage_permissions(), 0.5)
        Clock.schedule_once(self._fix_scroll_now, 0)
        Clock.schedule_once(self._fix_scroll_now, 0.3)


