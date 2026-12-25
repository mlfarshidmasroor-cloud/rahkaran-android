# -*- coding: utf-8 -*-
"""
هسته پردازش: ساخت اکسل ایمپورت قیمت راهکاران (RetailPriceListItems)
از روی ListData (لیست کالاها) و اکسل قیمت.

قاعده‌ها (استخراج‌شده از نمونه‌ها):
  * کلید اتصال: کاراکترهای ۶ تا ۱۰ کد کالا (مثلاً G1202D55410125C0M016 -> D5541)
    برابر «کد» در اکسل قیمت است (بدون حساسیت به حروف بزرگ/کوچک).
  * «فی» = «پایه نهایی» (قیمت با مالیات تقسیم بر ۱٫۱).
  * هر کالایی که قیمت داشته باشد (فعال یا غیرفعال) در خروجی می‌آید، به ترتیب ListData.
  * قالب فایل خروجی دقیقاً از روی فایل نمونه ساخته می‌شود.
"""
import base64
import datetime
import re
import zipfile
from xml.sax.saxutils import escape

import openpyxl

import template_data as T

MAX_ROWS_DEFAULT = 28000
OUT_PREFIX = "RetailPriceListItems_P"
SHEET_NAME = "الگوی پیش فرض."
HEADERS = [
    "کد محصول", "عنوان محصول", "فی", "قیمت مصرف کننده",
    "امکان تغییر فی در اسناد فروش", "درصد مجاز کاهش", "درصد مجاز افزایش",
]
NO_SPACE = re.compile(r"[\s‏‎‌\xa0]+")
MODEL_RE = re.compile(r"^[A-Za-z]\d{4}$")


def clean(v):
    """متن را از فاصله و کاراکترهای نامرئی پاک می‌کند."""
    if v is None:
        return ""
    return NO_SPACE.sub("", str(v))


def model_key(code):
    """کد مدل (۵ کاراکتر) از کد کامل کالا."""
    return code[5:10].upper() if len(code) >= 10 else ""


def _find_col(header, names, default):
    for i, h in enumerate(header):
        if h is not None and clean(h) in names:
            return i
    return default


# ---------------------------------------------------------------- خواندن ورودی‌ها
def read_prices(path, progress=None):
    """اکسل قیمت -> {کد مدل: فی}. فرمول‌ها با مقدار ذخیره‌شده یا محاسبه ساده پر می‌شوند."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    c_code = _find_col(header, {"کد"}, 0)
    c_tax = _find_col(header, {"بامالیاتنهایی"}, 2)
    c_base = _find_col(header, {"پایهنهایی"}, 3)
    prices, dups, bad = {}, [], []
    for n, r in enumerate(rows, start=2):
        if not r or len(r) <= max(c_code, c_tax, c_base):
            continue
        key = clean(r[c_code]).upper()
        if not key:
            continue
        tax, base = r[c_tax], r[c_base]
        tax = tax if isinstance(tax, (int, float)) else None
        base = base if isinstance(base, (int, float)) else None
        if base is None and tax is not None:
            base = tax / 1.1
        if base is None:
            bad.append((n, key))
            continue
        if key in prices and prices[key] != base:
            dups.append(key)
        prices[key] = base
    wb.close()
    return prices, dups, bad


def read_items(path):
    """ListData -> لیست رکوردها به ترتیب فایل."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    col = {clean(h): i for i, h in enumerate(header) if h is not None}
    miss = [k for k in ("شناسه", "کد") if k not in col]
    if miss:
        raise ValueError("ستون‌های لازم در ListData پیدا نشد: " + "، ".join(miss))
    i_id, i_c = col["شناسه"], col["کد"]
    i_t, i_s, i_cl = col.get("عنوان"), col.get("وضعیت"), col.get("عنوانطبقه")   # اختیاری
    items = []
    for r in rows:
        if not r or len(r) <= max(i_id, i_c):
            continue
        code = clean(r[i_c])
        if not code:
            continue
        get = lambda i: (r[i] if i is not None and i < len(r) else None)
        items.append({
            "id": r[i_id], "title": clean(get(i_t)) if get(i_t) else "",
            "code": code, "status": get(i_s) or "",
            # اگر ستون «عنوان طبقه» نبود، کالا محصول فرض می‌شود
            "cls": get(i_cl) if i_cl is not None else "محصول",
        })
    wb.close()
    return items


# ---------------------------------------------------------------- تطبیق
def match(items, prices):
    priced, unpriced, seen = [], [], set()
    used_keys = set()
    for it in items:
        code = it["code"]
        if code in seen:
            continue
        seen.add(code)
        k = model_key(code)
        if k in prices:
            priced.append((code, prices[k]))
            used_keys.add(k)
        elif MODEL_RE.match(k) and it["cls"] in ("محصول", "تولیدی") and len(code) >= 12:
            unpriced.append(it)
    orphan = sorted(k for k in prices if k not in used_keys)
    return priced, unpriced, orphan


# ---------------------------------------------------------------- نوشتن اکسل با قالب دقیق نمونه
def _num(v):
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return repr(v)
    return str(v)


def write_retail_file(path, rows):
    """rows = [(کد، فی)] -> فایل xlsx با همان XML/استایل‌های نمونه."""
    n = len(rows)
    sst = list(HEADERS) + ["خیر"]          # 0..6 سرستون‌ها، 7 = «خیر»
    out = [T.SHEET_HEAD, f'<dimension ref="A1:G{n + 1}"/>',
           '<sheetViews><sheetView rightToLeft="1" tabSelected="1" workbookViewId="0">'
           '<selection activeCell="A1" sqref="A1"/></sheetView></sheetViews>'
           '<sheetFormatPr defaultRowHeight="14.4" x14ac:dyDescent="0.3"/>',
           T.SHEET_COLS, "<sheetData>"]
    hdr = "".join(f'<c r="{c}1" s="{2 if c == "B" else 1}" t="s"><v>{i}</v></c>'
                  for i, c in enumerate("ABCDEFG"))
    out.append(f'<row r="1" spans="1:7" x14ac:dyDescent="0.3">{hdr}</row>')
    for i, (code, fi) in enumerate(rows):
        r = i + 2
        sp = "1:7" if r < 17 else "1:5"
        idx = 8 + i
        sst.append(code)
        if r == 2:   # ردیف اول مثل نمونه سلول‌های خالی استایل‌دار دارد
            cells = (f'<c r="A2" s="6" t="s"><v>{idx}</v></c><c r="B2" s="4"/>'
                     f'<c r="C2" s="7"><v>{_num(fi)}</v></c><c r="D2" s="5"/>'
                     f'<c r="E2" s="3" t="s"><v>7</v></c><c r="F2" s="3"/><c r="G2" s="3"/>')
        else:
            cells = (f'<c r="A{r}" s="6" t="s"><v>{idx}</v></c>'
                     f'<c r="C{r}" s="7"><v>{_num(fi)}</v></c>'
                     f'<c r="E{r}" s="3" t="s"><v>7</v></c>')
        out.append(f'<row r="{r}" spans="{sp}" x14ac:dyDescent="0.3">{cells}</row>')
    out.append(T.SHEET_TAIL)
    sheet = "".join(out)
    total_refs = 7 + 2 * n   # 7 سرستون + (کد و «خیر») برای هر ردیف
    sst_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
               f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               f'count="{total_refs}" uniqueCount="{len(sst)}">'
               + "".join(f"<si><t>{escape(s)}</t></si>" for s in sst) + "</sst>")
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    core = base64.b64decode(T.PARTS["docProps/core.xml"]).decode("utf8")
    core = re.sub(r"(<dcterms:created[^>]*>)[^<]*", r"\g<1>" + now, core)
    core = re.sub(r"(<dcterms:modified[^>]*>)[^<]*", r"\g<1>" + now, core)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, b64 in T.PARTS.items():
            data = core.encode("utf8") if name == "docProps/core.xml" else base64.b64decode(b64)
            z.writestr(name, data)
        z.writestr("xl/worksheets/sheet1.xml", sheet.encode("utf8"))
        z.writestr("xl/sharedStrings.xml", sst_xml.encode("utf8"))


def write_unpriced_file(path, unpriced, orphan_models):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "کالاهای بدون قیمت"
    ws.sheet_view.rightToLeft = True
    ws.append(["شناسه", "عنوان", "کد کالا", "کد مدل", "وضعیت"])
    for it in unpriced:
        ws.append([it["id"], it["title"], it["code"], model_key(it["code"]), it["status"]])
    for col, w in zip("ABCDE", (14, 34, 26, 12, 12)):
        ws.column_dimensions[col].width = w
    if orphan_models:
        w2 = wb.create_sheet("مدل‌های قیمت‌دار بدون کالا")
        w2.sheet_view.rightToLeft = True
        w2.append(["کد مدل در اکسل قیمت"])
        for k in orphan_models:
            w2.append([k])
        w2.column_dimensions["A"].width = 24
    wb.save(path)


# ---------------------------------------------------------------- قیمت دستی
_FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_manual(model_text, price_text, with_tax=True):
    """
    ورودی دستی کاربر -> (کد مدل بزرگ‌حرف، فی بدون مالیات).
    with_tax=True: قیمت واردشده «با مالیات» است و فی = قیمت ÷ 1.1
    with_tax=False: قیمت واردشده همان فی (بدون مالیات) است و بدون تغییر استفاده می‌شود.
    مبنای خروجی اکسل همیشه «فی» بدون مالیات است. خطا: ValueError با پیام فارسی.
    """
    model = clean(model_text).translate(_FA).upper()
    if not MODEL_RE.match(model):
        raise ValueError("کد مدل باید یک حرف و چهار رقم باشد، مثل D0991")
    price = parse_number(price_text)
    if price is None:
        raise ValueError("قیمت باید عدد باشد")
    if price <= 0:
        raise ValueError("قیمت باید بزرگ‌تر از صفر باشد")
    base = price / 1.1 if with_tax else price
    if isinstance(base, float) and abs(base - round(base)) < 1e-6:
        base = int(round(base))
    return model, base


def parse_number(text):
    """متن عددی (فارسی/انگلیسی، با جداکننده هزارگان) -> float یا None."""
    txt = clean(text).translate(_FA).replace(",", "").replace("\u066c", "").replace("\u066b", ".")
    try:
        return float(txt)
    except ValueError:
        return None


def base_price(tax_price):
    """فی (بدون مالیات) = قیمت با مالیات ÷ 1.1"""
    return tax_price / 1.1


def tax_price(base):
    """قیمت با مالیات = فی × 1.1"""
    return base * 1.1


# ---------------------------------------------------------------- اجرای کامل
def output_name(part, parts, base="RetailPriceListItems"):
    """یک پارت: RetailPriceListItems.xlsx ؛ بیش از یک پارت: RetailPriceListItems_P1.xlsx ..."""
    return f"{base}.xlsx" if parts == 1 else f"{base}_P{part}.xlsx"


def run(list_path, price_path, out_dir, max_rows=MAX_ROWS_DEFAULT, log=print,
        manual=None, only_manual=False):
    """
    manual: {کد مدل: فی بدون مالیات} ورودی دستی (روی اکسل قیمت‌ها اولویت دارد).
    only_manual: فقط کالاهای مدل‌های دستی در خروجی بیایند (اکسل قیمت لازم نیست).
    """
    import os
    manual = manual or {}
    if not price_path:
        only_manual = True
    prices = {}
    if price_path and not only_manual:
        log("خواندن اکسل قیمت‌ها...")
        prices, dups, bad = read_prices(price_path)
        log(f"   {len(prices):,} کد مدل قیمت‌دار")
        if dups:
            log(f"   هشدار: {len(set(dups))} کد مدل با قیمت‌های متفاوت تکرار شده (آخرین قیمت استفاده شد)")
        if bad:
            log(f"   هشدار: {len(bad)} ردیف قیمت بدون مقدار معتبر نادیده گرفته شد")
    elif not manual:
        raise ValueError("اکسل قیمت‌ها یا حداقل یک قیمت دستی لازم است.")
    for k, base in manual.items():
        if k in prices:
            log(f"   قیمت دستی {k} جایگزین قیمت اکسل شد")
        prices[k] = base
    if only_manual:
        prices = {k: prices[k] for k in manual}
        log(f"فقط {len(prices)} مدل دستی پردازش می‌شود.")
    log("خواندن ListData (ممکن است چند دقیقه طول بکشد)...")
    items = read_items(list_path)
    log(f"   {len(items):,} کالا")
    log("تطبیق قیمت‌ها...")
    priced, unpriced, orphan = match(items, prices)
    log(f"   {len(priced):,} کالای دارای قیمت  |  {len(unpriced):,} کالای بدون قیمت")
    missing = []
    for k in manual:
        n = sum(1 for c, _ in priced if model_key(c) == k)
        if n:
            log(f"   قیمت دستی {k}: {n:,} کالا")
        else:
            missing.append(k)
            log(f"   هشدار: مدل {k} در ListData هیچ کالایی ندارد")
    if not priced:
        raise ValueError("هیچ کالایی با قیمت پیدا نشد؛ ورودی‌ها را بررسی کنید.")
    os.makedirs(out_dir, exist_ok=True)
    starts = list(range(0, len(priced), max_rows))
    files = []
    for p, start in enumerate(starts, start=1):
        fn = os.path.join(out_dir, output_name(p, len(starts)))
        write_retail_file(fn, priced[start:start + max_rows])
        files.append(fn)
        log(f"   ساخته شد: {os.path.basename(fn)}")
    stale = [f for f in os.listdir(out_dir)
             if f.startswith("RetailPriceListItems") and f.endswith(".xlsx")
             and os.path.join(out_dir, f) not in files]
    if stale:
        log("   هشدار: فایل‌های قدیمی هم در پوشه خروجی هست و پاک نشده: " + "، ".join(sorted(stale)))
    nofn = None
    if not only_manual:
        nofn = os.path.join(out_dir, "کالاهای_بدون_قیمت.xlsx")
        write_unpriced_file(nofn, unpriced, orphan)
        log(f"   ساخته شد: {os.path.basename(nofn)}")
    return {"files": files, "unpriced_file": nofn, "priced": len(priced),
            "unpriced": 0 if only_manual else len(unpriced), "orphan": len(orphan),
            "items": len(items), "manual_missing": missing}


# =====================================================================================
#  بخش دوم: گروه‌بندی تخفیف (خروجی «گروه بندی محصول»)
#  قاعده (همان VLOOKUP اکسل شما): کلید = MID(کد،6،5) & "-" & RIGHT(کد،3) ، مثلاً R0223-088
#  کلید در «لیست پروموشن» (ستون «مدل رنگ») جستجو می‌شود و «درصد تخفیف» گروه کالا را می‌دهد.
# =====================================================================================
import template_group_data as TG

GROUP_FILE_NAME = "گروه بندی محصول.xlsx"
GROUP_HEADERS = [
    "ردیف کمکی", "عنوان گروه‌بندی", "ردیف کمکی اطلاعات گروه‌ها", "کد گروه",
    "عنوان گروه", "کد پدر", "ردیف کمکی اعضای گروه", "عضو (کالا)",
]


def color_key(code):
    """مدل-رنگ از کد کامل کالا: حروف ۶ تا ۱۰ + «-» + ۳ کاراکتر آخر."""
    c = clean(code)
    return (c[5:10] + "-" + c[-3:]).upper() if len(c) >= 10 else ""


def read_id_codes(path):
    """ListData -> [(شناسه، کد)] ؛ فقط ستون‌های «شناسه» و «کد» لازم است (ستون‌های دیگر مهم نیستند)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    col = {clean(h): i for i, h in enumerate(header) if h is not None}
    miss = [k for k in ("شناسه", "کد") if k not in col]
    if miss:
        raise ValueError("ستون‌های لازم در ListData پیدا نشد: " + "، ".join(miss))
    i_id, i_c = col["شناسه"], col["کد"]
    out = []
    for r in rows:
        if not r or len(r) <= max(i_id, i_c):
            continue
        if r[i_id] is None or not r[i_c]:
            continue
        out.append((r[i_id], clean(r[i_c])))
    wb.close()
    return out


def read_discounts(path):
    """
    لیست پروموشن -> ({مدل-رنگ: درصد تخفیف}، تعداد ردیف نامعتبر).
    ردیف سرستون (شامل «مدل رنگ» و «درصد تخفیف») خودکار پیدا می‌شود.
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    c_key = c_model = c_color = c_pct = None
    disc, bad, header_found = {}, 0, False
    for row in ws.iter_rows(values_only=True):
        if not header_found:
            names = [clean(v) if v is not None else "" for v in row]
            if "درصدتخفیف" in names and ("مدلرنگ" in names or "مدل" in names):
                header_found = True
                c_pct = names.index("درصدتخفیف")
                c_key = names.index("مدلرنگ") if "مدلرنگ" in names else None
                c_model = names.index("مدل") if "مدل" in names else None
                c_color = names.index("رنگ") if "رنگ" in names else None
            continue
        if not row or all(v is None for v in row):
            continue
        key = clean(row[c_key]).upper() if c_key is not None and c_key < len(row) else ""
        if not key and c_model is not None and c_color is not None:
            key = (clean(row[c_model]) + "-" + clean(row[c_color])).upper()
        pct = row[c_pct] if c_pct < len(row) else None
        if not key:
            continue
        if not isinstance(pct, (int, float)):
            bad += 1
            continue
        disc[key] = int(pct) if float(pct).is_integer() else pct
    wb.close()
    if not header_found:
        raise ValueError("در اکسل تخفیف‌ها ستون «درصد تخفیف» و «مدل رنگ» پیدا نشد.")
    return disc, bad


def match_discounts(id_codes, disc, include_zero=False):
    """-> ([(شناسه، درصد)] به ترتیب ListData، تعداد ردیف صفر درصدی حذف‌شده)."""
    rows, seen, zero = [], set(), 0
    for i, code in id_codes:
        if i in seen:
            continue
        pct = disc.get(color_key(code))
        if pct is None:
            continue
        seen.add(i)
        if pct == 0 and not include_zero:
            zero += 1
            continue
        rows.append((i, pct))
    return rows, zero


def write_group_file(path, group_name, rows):
    """rows = [(شناسه کالا، درصد)] -> «گروه بندی محصول» با همان XML/استایل‌های نمونه."""
    n = len(rows)
    last = n + 1
    out = [TG.SHEET_HEAD, f'<dimension ref="A1:H{last}"/>',
           '<sheetViews><sheetView rightToLeft="1" tabSelected="1" workbookViewId="0">'
           '<selection activeCell="A1" sqref="A1"/></sheetView></sheetViews>'
           '<sheetFormatPr defaultRowHeight="14.4" x14ac:dyDescent="0.3"/>',
           TG.SHEET_COLS, "<sheetData>", TG.ROW1]
    for k, (item_id, pct) in enumerate(rows, start=1):
        r = k + 1
        out.append(f'<row r="{r}" spans="1:8" x14ac:dyDescent="0.3">'
                   f'<c r="A{r}"><v>{k}</v></c><c r="B{r}" t="s"><v>8</v></c>'
                   f'<c r="D{r}" s="9"><v>{_num(pct)}</v></c><c r="E{r}" s="9"><v>{_num(pct)}</v></c>'
                   f'<c r="G{r}" s="1"><v>{k}</v></c><c r="H{r}" s="8"><v>{_num(item_id)}</v></c></row>')
    out.append(TG.SHEET_TAIL.replace("{LAST}", str(last)))
    sheet = "".join(out)
    sst_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
               f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               f'count="{8 + n}" uniqueCount="9">'
               + "".join(f"<si><t>{escape(s)}</t></si>" for s in GROUP_HEADERS + [group_name]) + "</sst>")
    workbook = TG.WORKBOOK.replace("{LAST}", str(last))
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    coreprops = base64.b64decode(TG.PARTS["docProps/core.xml"]).decode("utf8")
    coreprops = re.sub(r"(<dcterms:created[^>]*>)[^<]*", r"\g<1>" + now, coreprops)
    coreprops = re.sub(r"(<dcterms:modified[^>]*>)[^<]*", r"\g<1>" + now, coreprops)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, b64 in TG.PARTS.items():
            z.writestr(name, coreprops.encode("utf8") if name == "docProps/core.xml" else base64.b64decode(b64))
        z.writestr("xl/workbook.xml", workbook.encode("utf8"))
        z.writestr("xl/worksheets/sheet1.xml", sheet.encode("utf8"))
        z.writestr("xl/sharedStrings.xml", sst_xml.encode("utf8"))


def run_grouping(list_path, promo_path, out_dir, group_name, include_zero=False, log=print):
    import os
    group_name = (group_name or "").strip()
    if not group_name:
        raise ValueError("عنوان گروه‌بندی را وارد کنید.")
    log("خواندن لیست تخفیف‌ها...")
    disc, bad = read_discounts(promo_path)
    log(f"   {len(disc):,} مدل-رنگ در لیست تخفیف")
    if bad:
        log(f"   هشدار: {bad} ردیف بدون درصد تخفیف معتبر نادیده گرفته شد")
    log("خواندن ListData (ممکن است چند دقیقه طول بکشد)...")
    id_codes = read_id_codes(list_path)
    log(f"   {len(id_codes):,} کالا")
    log("تطبیق تخفیف‌ها...")
    rows, zero = match_discounts(id_codes, disc, include_zero)
    if not rows:
        raise ValueError("هیچ کالایی با تخفیف پیدا نشد؛ ورودی‌ها را بررسی کنید.")
    counts = {}
    for _, p in rows:
        counts[p] = counts.get(p, 0) + 1
    for p in sorted(counts, reverse=True):
        log(f"   گروه {p}٪: {counts[p]:,} کالا")
    if zero:
        log(f"   {zero:,} کالای دارای ۰٪ تخفیف در خروجی نیامد")
    os.makedirs(out_dir, exist_ok=True)
    fn = os.path.join(out_dir, GROUP_FILE_NAME)
    write_group_file(fn, group_name, rows)
    log(f"   ساخته شد: {os.path.basename(fn)}")
    return {"file": fn, "members": len(rows), "groups": len(counts), "zero_skipped": zero,
            "counts": counts, "items": len(id_codes)}


# =====================================================================================
#  بخش «گروه بندی تخفیف ثابت»: مثل گروه‌بندی حراج رنگی ولی رنگ مهم نیست؛ درصد روی «مدل» (۵ حرف) اعمال می‌شود
#  یعنی همه رنگ‌ها و سایزهای آن مدل در ListData همان درصد را می‌گیرند. قالب خروجی همان گروه‌بندی محصول است.
# =====================================================================================
FIXED_FILE_NAME = "گروه بندی تخفیف ثابت.xlsx"
_MODEL_RE = re.compile(r"^[A-Za-z]\d{4}$")


def read_fixed_discounts(path):
    """
    لیست تخفیف ثابت -> ({مدل: درصد}، تعداد ردیف نامعتبر، تعداد مدل با درصد متناقض، [مدل‌های با درصد مشکوک]).
    اولین شیتی که سرستون «مدل» و «درصد تخفیف» دارد خوانده می‌شود (سرستون در هر ردیفی باشد پیدا می‌شود).
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    disc, bad, conflict, odd, found = {}, 0, 0, [], False
    for ws in wb.worksheets:
        c_model = c_pct = None
        for row in ws.iter_rows(values_only=True):
            if c_model is None:
                names = [clean(v) if v is not None else "" for v in row]
                if "مدل" in names and "درصدتخفیف" in names:
                    c_model, c_pct = names.index("مدل"), names.index("درصدتخفیف")
                    found = True
                continue
            if not row or len(row) <= max(c_model, c_pct) or row[c_model] is None:
                continue
            model = clean(row[c_model]).upper()
            if not model:
                continue
            pct = row[c_pct]
            if isinstance(pct, bool) or not isinstance(pct, (int, float)) or pct < 0 or pct > 100 or not _MODEL_RE.match(model):
                bad += 1
                continue
            pct = int(pct) if float(pct).is_integer() else pct
            if 0 < pct < 1:
                odd.append(model)
            if model in disc:
                if disc[model] != pct:
                    conflict += 1
                continue
            disc[model] = pct
        if found:
            break
    wb.close()
    if not found:
        raise ValueError("در اکسل تخفیف ثابت ستون «مدل» و «درصد تخفیف» پیدا نشد.")
    return disc, bad, conflict, odd


def match_fixed(id_codes, disc, include_zero=False):
    """هر کالای ListData که مدلش (حروف ۶ تا ۱۰ کد) در لیست باشد -> ([(شناسه، درصد)] به ترتیب ListData، تعداد صفر درصدی حذف‌شده)."""
    rows, seen, zero = [], set(), 0
    for i, code in id_codes:
        if i in seen:
            continue
        pct = disc.get(model_key(code))
        if pct is None:
            continue
        seen.add(i)
        if pct == 0 and not include_zero:
            zero += 1
            continue
        rows.append((i, pct))
    return rows, zero


def run_fixed(list_path, fixed_path, out_dir, group_name, include_zero=False, log=print):
    import os
    group_name = (group_name or "").strip()
    if not group_name:
        raise ValueError("عنوان گروه‌بندی را وارد کنید.")
    log("خواندن لیست تخفیف ثابت...")
    disc, bad, conflict, odd = read_fixed_discounts(fixed_path)
    cnt = {}
    for v in disc.values():
        cnt[v] = cnt.get(v, 0) + 1
    log(f"   {len(disc):,} مدل در لیست (" + "، ".join(f"{k}٪: {v}" for k, v in sorted(cnt.items(), reverse=True)) + ")")
    if bad:
        log(f"   هشدار: {bad} ردیف با مدل یا درصد نامعتبر نادیده گرفته شد")
    if conflict:
        log(f"   هشدار: {conflict} ردیف با درصد متفاوت برای مدل تکراری (اولین درصد استفاده شد)")
    if odd:
        log(f"   هشدار: درصد کمتر از ۱ برای مدل‌های {'، '.join(sorted(set(odd))[:5])} ... (آیا درصد را به‌صورت کسری نوشته‌اید؟)")
    log("خواندن ListData (ممکن است چند دقیقه طول بکشد)...")
    id_codes = read_id_codes(list_path)
    log(f"   {len(id_codes):,} کالا")
    rows, zero = match_fixed(id_codes, disc, include_zero)
    if not rows:
        raise ValueError("هیچ کالایی با مدل‌های لیست تخفیف ثابت در ListData پیدا نشد؛ ورودی‌ها را بررسی کنید.")
    in_data = {model_key(c) for _, c in id_codes}
    absent = sorted(set(disc) - in_data)
    if absent:
        log(f"   {len(absent)} مدل لیست در ListData کالایی نداشت: " + "، ".join(absent[:8]) + (" ..." if len(absent) > 8 else ""))
    counts = {}
    for _, p in rows:
        counts[p] = counts.get(p, 0) + 1
    for p in sorted(counts, reverse=True):
        log(f"   گروه {p}٪: {counts[p]:,} کالا")
    if zero:
        log(f"   {zero:,} کالای دارای ۰٪ تخفیف در خروجی نیامد")
    os.makedirs(out_dir, exist_ok=True)
    fn = os.path.join(out_dir, FIXED_FILE_NAME)
    write_group_file(fn, group_name, rows)
    log(f"   ساخته شد: {os.path.basename(fn)}")
    return {"file": fn, "members": len(rows), "groups": len(counts), "zero_skipped": zero,
            "counts": counts, "items": len(id_codes), "absent": len(absent)}


# =====================================================================================
#  بخش سوم: گروه‌بندی محصولات اوت‌لت (خروجی با قالب نمونه «اوت لت»)
#  کد کالا مثل G1372J2563404400Z014 :  حروف ۶ تا ۱۰ = مدل (J2563)، ۲ کاراکتر بعد = سایز (40)،
#  رقم بعد از سایز (4) = درجه ؛ درجه ۴ یعنی اوت‌لت.  سه کاراکتر آخر = رنگ (Z014 -> «014»).
#  درصد از «لیست درصد اوت‌لت» با کلید مدل-رنگ (مثل J2563-014) خوانده می‌شود.
# =====================================================================================
import template_outlet_data as TO

OUTLET_FILE_NAME = "گروه بندی اوت لت.xlsx"
OUTLET_GRADE = "4"
_KEY_RE = re.compile(r"^[A-Za-z]\d{4}-[A-Za-z0-9]{3}$")


def is_outlet(code):
    """درجه ۴ بودن: رقم بلافاصله بعد از مدل (۵ حرف) و سایز (۲ حرف) = کاراکتر شماره ۱۳."""
    c = clean(code)
    return len(c) >= 13 and c[12] == OUTLET_GRADE


def read_outlet_percents(path):
    """
    لیست درصد اوت‌لت (معمولاً خروجی Pivot: ستون «Row Labels» و ستون‌هایی با عنوان درصد، مثل 25 و 40)
    -> ({مدل-رنگ: درصد}، تعداد کلید تکراری، تعداد کلید با درصد متناقض).
    ردیف‌هایی که شکل «مدل-رنگ» ندارند (سرستون/جمع کل) نادیده گرفته می‌شوند.
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    pct, dup, conflict = {}, 0, 0
    for r in rows:
        key_idx = next((j for j, v in enumerate(r) if v is not None and _KEY_RE.match(clean(v))), None)
        if key_idx is None:
            continue
        key = clean(r[key_idx]).upper()
        vals = []
        for j, v in enumerate(r):
            if j == key_idx:
                continue
            t = _num_or_none(v)
            if t is not None and 0 < t <= 100:
                vals.append(t)
        if not vals:
            continue
        p = vals[0]
        p = int(p) if float(p).is_integer() else p
        if key in pct:
            dup += 1
            if pct[key] != p:
                conflict += 1
            continue
        pct[key] = p
    if not pct:
        raise ValueError("در لیست درصد اوت‌لت هیچ ردیفی به شکل «مدل-رنگ» (مثل J2563-014) با درصد پیدا نشد.")
    return pct, dup, conflict


def _num_or_none(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).strip().translate(_FA))
    except ValueError:
        return None


OUTLET_DEFAULT_PCT = 25


def match_outlet(id_codes, pct, default_pct=OUTLET_DEFAULT_PCT):
    """
    کالاهای درجه ۴ را جدا می‌کند. درصد هر کالا از لیست درصد خوانده می‌شود؛ کالای درجه ۴ که در لیست نباشد
    درصد پیش‌فرض (۲۵) می‌گیرد.
    -> (ردیف‌ها [(شناسه، درصد، پیش‌فرض‌است؟)] به ترتیب ListData، تعداد درجه ۴)
    """
    rows, seen, total = [], set(), 0
    for i, code in id_codes:
        if i in seen or not is_outlet(code):
            continue
        seen.add(i)
        total += 1
        p = pct.get(color_key(code))
        rows.append((i, default_pct, True) if p is None else (i, p, False))
    return rows, total


def write_outlet_file(path, group_name, rows):
    """rows = [(شناسه کالا، درصد)] -> فایل با همان XML/استایل‌های نمونه اوت‌لت."""
    n = len(rows)
    last = n + 1
    out = [TO.SHEET_HEAD, f'<dimension ref="A1:H{last}"/>',
           '<sheetViews><sheetView rightToLeft="1" tabSelected="1" workbookViewId="0">'
           '<selection activeCell="A1" sqref="A1"/></sheetView></sheetViews>'
           '<sheetFormatPr defaultRowHeight="14.4" x14ac:dyDescent="0.3"/>',
           TO.SHEET_COLS, "<sheetData>", TO.ROW1]
    for k, (item_id, p) in enumerate(rows, start=1):
        r = k + 1
        out.append(f'<row r="{r}" spans="1:8" x14ac:dyDescent="0.3">'
                   f'<c r="A{r}"><v>{k}</v></c><c r="B{r}" t="s"><v>8</v></c>'
                   f'<c r="D{r}"><v>{_num(p)}</v></c><c r="E{r}"><v>{_num(p)}</v></c>'
                   f'<c r="G{r}" s="1"><v>{k}</v></c><c r="H{r}" s="8"><v>{_num(item_id)}</v></c></row>')
    out.append(TO.SHEET_TAIL)
    sheet = "".join(out)
    sst_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
               f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               f'count="{8 + n}" uniqueCount="9">'
               + "".join(f"<si><t>{escape(s)}</t></si>" for s in GROUP_HEADERS + [group_name]) + "</sst>")
    workbook = TO.WORKBOOK.replace("$A$1:$H$9959", f"$A$1:$H${last}")
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    coreprops = base64.b64decode(TO.PARTS["docProps/core.xml"]).decode("utf8")
    coreprops = re.sub(r"(<dcterms:created[^>]*>)[^<]*", r"\g<1>" + now, coreprops)
    coreprops = re.sub(r"(<dcterms:modified[^>]*>)[^<]*", r"\g<1>" + now, coreprops)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, b64 in TO.PARTS.items():
            z.writestr(name, coreprops.encode("utf8") if name == "docProps/core.xml" else base64.b64decode(b64))
        z.writestr("xl/workbook.xml", workbook.encode("utf8"))
        z.writestr("xl/worksheets/sheet1.xml", sheet.encode("utf8"))
        z.writestr("xl/sharedStrings.xml", sst_xml.encode("utf8"))


def read_list_full(path):
    """ListData -> [(شناسه، عنوان، کد خام)] با همان مقدار اصلی سلول‌ها (برای ساخت لیست اوت‌لت)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    col = {clean(h): i for i, h in enumerate(header) if h is not None}
    miss = [k for k in ("شناسه", "کد") if k not in col]
    if miss:
        raise ValueError("ستون‌های لازم در ListData پیدا نشد: " + "، ".join(miss))
    i_id, i_c = col["شناسه"], col["کد"]
    i_t = col.get("عنوان")
    out = []
    for r in rows:
        if not r or len(r) <= max(i_id, i_c) or r[i_id] is None or not r[i_c]:
            continue
        title = r[i_t] if i_t is not None and i_t < len(r) and r[i_t] is not None else ""
        out.append((r[i_id], str(title), str(r[i_c])))
    wb.close()
    return out


LISTDATA_OUT_NAME = "ListData اوت لت.xlsx"
_LD_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="10"/><name val="Tahoma"/></font>'
    '<font><b/><sz val="10"/><name val="Tahoma"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor theme="0" tint="-0.14999847407452621"/>'
    '<bgColor indexed="64"/></patternFill></fill></fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    '<border><left style="thin"><color indexed="64"/></left><right style="thin"><color indexed="64"/></right><top style="thin"><color indexed="64"/></top>'
    '<bottom style="thin"><color indexed="64"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0">'
    '<alignment horizontal="right"/></xf></cellStyleXfs><cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment horizontal="right"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"><alignment horizontal="right"/></xf>'
    '<xf numFmtId="3" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"><alignment horizontal="right"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"><alignment horizontal="right"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"><alignment horizontal="right"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyBorder="1"><alignment horizontal="right"/></xf></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles><dxfs count="0"/><tableStyles count="0" defaultTableStyle="TableStyleMedium9" defaultPivotStyle="PivotStyleLight16"/></styleSheet>')
_LD_SHEET = "حداکثر 2000000 رکورد"


def write_outlet_listdata(path, items, theme_b64=None):
    """
    لیست دیتای اوت‌لت با همان ستون‌ها/استایل‌های ListData: شناسه، عنوان، کد، 25، 40.
    items = [(شناسه، عنوان، کد، درصد)] ؛ درصد ۲۵ زیر ستون «25» و درصد ۴۰ زیر ستون «40» به‌صورت مقدار (نه فرمول) می‌آید.
    """
    n = len(items)
    last = n + 1
    strings, idx = [], {}

    def si(t):
        if t not in idx:
            idx[t] = len(strings)
            strings.append(t)
        return idx[t]

    ns = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    rows = ['<row r="1" spans="1:5"><c r="A1" s="3" t="s"><v>%d</v></c><c r="B1" s="3" t="s"><v>%d</v></c>'
            '<c r="C1" s="3" t="s"><v>%d</v></c><c r="D1" s="4"><v>25</v></c><c r="E1" s="4"><v>40</v></c></row>'
            % (si("شناسه"), si("عنوان"), si("کد"))]
    refs = 3
    for k, (item_id, title, code, p) in enumerate(items, start=2):
        d = f'<c r="D{k}" s="5"><v>25</v></c>' if p == 25 else ""
        e = f'<c r="E{k}" s="5"><v>40</v></c>' if p == 40 else ""
        rows.append(f'<row r="{k}" spans="1:5"><c r="A{k}" s="2"><v>{_num(item_id)}</v></c>'
                    f'<c r="B{k}" s="1" t="s"><v>{si(title)}</v></c><c r="C{k}" s="1" t="s"><v>{si(code)}</v></c>{d}{e}</row>')
        refs += 2
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet ' + ns + '>'
             f'<dimension ref="A1:E{last}"/><sheetViews><sheetView rightToLeft="1" tabSelected="1" workbookViewId="0">'
             '<selection activeCell="A1" sqref="A1"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="13.2"/>'
             '<cols><col min="1" max="1" width="10.109375" bestFit="1" customWidth="1"/><col min="2" max="2" width="8.33203125" customWidth="1"/>'
             '<col min="3" max="3" width="25.6640625" bestFit="1" customWidth="1"/><col min="4" max="5" width="25.6640625" customWidth="1"/></cols>'
             '<sheetData>' + "".join(rows) + '</sheetData>'
             f'<autoFilter ref="A1:E{last}"/><pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>')
    sst = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
           f'count="{refs}" uniqueCount="{len(strings)}">'
           + "".join(f'<si><t xml:space="preserve">{escape(t)}</t></si>' for t in strings) + "</sst>")
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook ' + ns + '><bookViews><workbookView/></bookViews>'
          f'<sheets><sheet name="{_LD_SHEET}" sheetId="1" r:id="rId1"/></sheets><definedNames>'
          f"<definedName name=\"_xlnm._FilterDatabase\" localSheetId=\"0\" hidden=\"1\">'{_LD_SHEET}'!$A$1:$E${last}</definedName></definedNames></workbook>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
    root = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", root)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/styles.xml", _LD_STYLES)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/sharedStrings.xml", sst)


def _emit_outlet(out_dir, group_name, full, rows, log):
    """نوشتن دو خروجی اوت‌لت: «گروه بندی اوت لت» و «ListData اوت لت». rows = [(شناسه، درصد، ...)]"""
    import os
    os.makedirs(out_dir, exist_ok=True)
    fn = os.path.join(out_dir, OUTLET_FILE_NAME)
    write_outlet_file(fn, group_name, [(r[0], r[1]) for r in rows])
    log(f"   ساخته شد: {os.path.basename(fn)}")
    by_id = {i: (t, c) for i, t, c in full}
    other = sorted({r[1] for r in rows if r[1] not in (25, 40)})
    fn2 = os.path.join(out_dir, LISTDATA_OUT_NAME)
    write_outlet_listdata(fn2, [(r[0], by_id[r[0]][0], by_id[r[0]][1], r[1]) for r in rows])
    log(f"   ساخته شد: {os.path.basename(fn2)}")
    if other:
        log("   توجه: درصدهای " + "، ".join(map(str, other)) + " در ستون‌های 25 و 40 لیست‌دیتا جا ندارند (در خروجی اصلی هستند)")
    return fn, fn2


def read_group_codes(path):
    """اکسل گروه‌بندی فعلی راهکاران (۲۵ یا ۴۰) -> مجموعه کدهای ۲۰ رقمی.  شناسه‌های این فایل‌ها نامعتبرند و استفاده نمی‌شوند."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    names = [clean(h) if h is not None else "" for h in header]
    if "کدمحصول" not in names and "کد" not in names and "عضو(کالا)" in names:
        wb.close()
        raise ValueError("این فایل خروجی «گروه بندی اوت لت» همین برنامه است (شناسه کالا دارد، کد ندارد)؛ "
                         "در بخش پایه راهکاران، اکسل خروجی خود راهکاران (۲۵ یا ۴۰) را بدهید.")
    col = next((names.index(n) for n in ("کدمحصول", "کد", "کدکالا") if n in names), None)
    if col is None:
        wb.close()
        raise ValueError("ستون «کد محصول» در اکسل گروه‌بندی پیدا نشد: " + path)
    out, seen = [], set()
    for r in rows:
        if r and len(r) > col and r[col]:
            c = clean(r[col])
            if c and c not in seen:
                seen.add(c)
                out.append(c)
    wb.close()
    return out


def sniff_kind(path):
    """نوع اکسل را از سرستون‌ها حدس می‌زند: 'ours' (خروجی گروه بندی همین برنامه)، 'rahkaran' (خروجی گروه‌بندی راهکاران)،
    'listdata'، 'pivot' (لیست مدل-رنگ)، یا 'unknown'."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    head = []
    for k, r in enumerate(ws.iter_rows(max_row=6, values_only=True)):
        head.append([clean(v) if v is not None else "" for v in r])
    wb.close()
    h0 = head[0] if head else []
    if "عضو(کالا)" in h0 and "کدگروه" in h0:
        return "ours"
    if "کدمحصول" in h0:
        return "rahkaran"
    if "شناسه" in h0 and "کد" in h0 and "عنوان" in h0:
        return "listdata"
    if any(_KEY_RE.match(c) for row in head for c in row if c):
        return "pivot"
    return "unknown"


_KIND_FA = {"ours": "خروجی «گروه بندی اوت لت» همین برنامه", "rahkaran": "خروجی گروه‌بندی راهکاران (۲۵ یا ۴۰)",
            "listdata": "لیست دیتا", "pivot": "لیست مدل-رنگ و درصد", "unknown": "نامشخص"}


def read_our_output(path, id2code):
    """
    خروجی قبلی «گروه بندی اوت لت» همین برنامه -> ({مدل-رنگ: درصد}، تعداد شناسه‌های بدون کالا در لیست دیتا، تعداد ردیف).
    درصد از ستون «کد گروه» و عضو از ستون «عضو (کالا)» خوانده می‌شود؛ مدل-رنگ از کد کالای همان شناسه در لیست دیتا می‌آید.
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [clean(h) if h is not None else "" for h in next(rows)]
    ig, im = header.index("کدگروه"), header.index("عضو(کالا)")
    keys, lost, n = {}, 0, 0
    for r in rows:
        if not r or len(r) <= max(ig, im) or r[im] is None:
            continue
        n += 1
        code = id2code.get(r[im])
        if code is None:
            lost += 1
            continue
        p = _num_or_none(r[ig])
        if p is None:
            continue
        p = int(p) if float(p).is_integer() else p
        k = color_key(code)
        if keys.get(k) != 40:            # اگر یک مدل-رنگ دو درصد داشت، ۴۰ برنده است
            keys[k] = p
    wb.close()
    return keys, lost, n


def load_outlet_state(path):
    """پایه ذخیره‌شده از اجرای قبلی: مجموعه مدل-رنگ‌هایی که ۴۰٪ هستند (یا None)."""
    import json
    try:
        with open(path, encoding="utf8") as f:
            d = json.load(f)
        return set(d["keys40"]), d.get("saved", "")
    except Exception:
        return None


def save_outlet_state(path, keys40):
    import json, os
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf8") as f:
            json.dump({"keys40": sorted(keys40), "saved": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}, f)
        return True
    except Exception:
        return False


def run_outlet_update(list_path, update_path, out_dir, group_name, p25_path=None, p40_path=None,
                      state_path=None, log=print):
    """
    آپدیت درصدهای اوت‌لت (عضویت گروه بر اساس «مدل-رنگ» است، نه کد کامل).
    ورودی‌ها: لیست دیتای کل کالاها + لیست آپدیت (مدل-رنگ‌هایی که ۴۰٪ می‌شوند) ؛
    «پایه ۴۰٪ قبلی» (اختیاری) از یکی از این دو راه می‌آید:
      الف) اکسل‌های گروه ۲۵ و ۴۰ فعلی راهکاران (فقط «کد محصول» آن‌ها خوانده می‌شود، شناسه‌هایشان نامعتبر است)
      ب) ذخیره اجرای قبلی همین برنامه (state_path)
    درصد نهایی هر کالای درجه ۴ (شناسه همیشه از لیست دیتا):
      مدل-رنگ در لیست آپدیت ← ۴۰٪ ؛ وگرنه مدل-رنگ در پایه ۴۰٪ ← ۴۰٪ ؛ وگرنه ۲۵٪.
    """
    group_name = (group_name or "").strip()
    if not group_name:
        raise ValueError("عنوان گروه‌بندی را وارد کنید.")
    c25 = c40 = ()
    base40, base_src = set(), "ندارد"
    if p40_path or p25_path:
        c25 = read_group_codes(p25_path) if p25_path else []
        c40 = read_group_codes(p40_path) if p40_path else []
        log(f"پایه از اکسل‌های راهکاران: گروه ۲۵٪ = {len(c25):,} کالا   |   گروه ۴۰٪ = {len(c40):,} کالا")
        base40 = {color_key(c) for c in c40}
        base25 = {color_key(c) for c in c25}
        mixed = base40 & base25
        if mixed:
            log(f"   هشدار: {len(mixed)} مدل-رنگ هم در گروه ۲۵ هست هم ۴۰ (۴۰٪ در نظر گرفته شد)")
        base_src = "اکسل‌های راهکاران"
    elif state_path and load_outlet_state(state_path):
        base40, saved = load_outlet_state(state_path)
        log(f"پایه ۴۰٪ از ذخیره اجرای قبلی برنامه ({saved}): {len(base40):,} مدل-رنگ")
        base_src = "اجرای قبلی"
    else:
        log("هشدار: پایه ۴۰٪ قبلی در دسترس نیست (نه اکسل گروه‌ها داده شد نه اجرای قبلی ذخیره است)؛")
        log("   فقط مدل-رنگ‌های لیست آپدیت ۴۰٪ می‌شوند و بقیه کالاهای درجه ۴ ۲۵٪ می‌گیرند.")
    kind = sniff_kind(update_path)
    log(f"خواندن لیست آپدیت ({_KIND_FA[kind]}) ...")
    log("خواندن لیست دیتا (ممکن است چند دقیقه طول بکشد)...")
    full = read_list_full(list_path)
    log(f"   {len(full):,} کالا")
    if kind == "ours":
        id2code = {i: clean(c) for i, t, c in full}
        upd_raw, lost_ids, n_rows = read_our_output(update_path, id2code)
        upd = {k for k, v in upd_raw.items() if v == 40}
        dup = conflict = 0
        forced = []
        log(f"   {n_rows:,} ردیف در خروجی قبلی؛ مدل-رنگ‌های ۴۰٪ آن: {len(upd):,}")
        if lost_ids:
            log(f"   هشدار: {lost_ids:,} شناسه خروجی قبلی در لیست دیتای فعلی نبود (نادیده گرفته شد)")
    elif kind == "rahkaran":
        raise ValueError("این فایل خروجی گروه‌بندی راهکاران است. آن را در بخش «پایه قبلی از اکسل‌های راهکاران» بدهید؛ "
                         "اینجا لیست آپدیت (مدل و رنگ) یا خروجی قبلی «گروه بندی اوت لت» همین برنامه را بدهید.")
    else:
        upd_raw, dup, conflict = read_outlet_percents(update_path)
        upd = set(upd_raw)                  # طبق قاعده کار: همه مدل-رنگ‌های لیست آپدیت ۴۰٪ می‌شوند
        forced = sorted(k for k, v in upd_raw.items() if v != 40)
        log(f"   {len(upd):,} مدل-رنگ در لیست آپدیت (همگی ۴۰٪)")
        if forced:
            log(f"   توجه: {len(forced)} مدل-رنگ در فایل عدد دیگری (مثلا 25) داشتند ولی طبق قاعده ۴۰٪ شدند: "
                + "، ".join(forced[:6]) + (" ..." if len(forced) > 6 else ""))
        if dup:
            log(f"   هشدار: {dup} کلید تکراری در لیست آپدیت")

    s25, s40 = set(c25), set(c40)
    rows, seen, total_g4 = [], set(), 0
    added = from25 = new_default = 0
    used = set()
    for i, t, raw in full:
        if i in seen:
            continue
        code = clean(raw)
        if not is_outlet(code):
            continue
        seen.add(i)
        total_g4 += 1
        key = color_key(code)
        if key in upd:
            used.add(key)
            p = 40
            if key not in base40:
                added += 1
                if code in s25:
                    from25 += 1
        elif key in base40:
            p = 40
        else:
            p = 25
            if base_src != "ندارد" and code not in s25:
                new_default += 1
        rows.append((i, p, False))
    if not rows:
        raise ValueError("هیچ کالای درجه ۴ (اوت‌لت) در لیست دیتا پیدا نشد؛ ورودی را بررسی کنید.")
    counts = {}
    for _, p, _ in rows:
        counts[p] = counts.get(p, 0) + 1
    log(f"   کالاهای اوت‌لت (درجه ۴): {total_g4:,}")
    for p in sorted(counts, reverse=True):
        log(f"   گروه نهایی {p}٪: {counts[p]:,} کالا")
    log(f"   تازه به ۴۰٪ اضافه شد (مدل-رنگ‌شان قبلا ۴۰٪ نبود): {added:,}" + (f"  (از این تعداد قبلا در گروه ۲۵٪ بود: {from25:,})" if p25_path else ""))
    if upd - used:
        log(f"   {len(upd - used)} مدل-رنگ لیست آپدیت هیچ کالای درجه ۴ در لیست دیتا نداشت")
    if (c25 or c40):
        known = {clean(r[2]) for r in full}
        lost = [c for c in list(c25) + list(c40) if c not in known]
        if lost:
            log(f"   {len(lost):,} کد از اکسل‌های گروه در لیست دیتا نبود")
    fn, fn2 = _emit_outlet(out_dir, group_name, full, rows, log)
    if state_path:
        ok = save_outlet_state(state_path, base40 | upd)
        log("   پایه ۴۰٪ برای دفعه بعد ذخیره شد" if ok else "   هشدار: ذخیره پایه برای دفعه بعد ممکن نشد")
    return {"file": fn, "listdata_file": fn2, "members": len(rows), "groups": len(counts), "counts": counts,
            "items": len(full), "outlet_total": total_g4, "n40": counts.get(40, 0), "n25": counts.get(25, 0),
            "added": added, "from25": from25, "base": base_src, "forced": len(forced)}


def run_outlet(list_path, pct_path, out_dir, group_name, log=print):
    import os
    group_name = (group_name or "").strip()
    if not group_name:
        raise ValueError("عنوان گروه‌بندی را وارد کنید.")
    kind = sniff_kind(pct_path)
    if kind in ("rahkaran", "ours", "listdata"):
        raise ValueError(f"فایل انتخاب‌شده «{_KIND_FA[kind]}» است، نه لیست درصد اوت‌لت (مدل-رنگ مثل J2563-014 و درصد).\n"
                         "برای استفاده از خروجی راهکاران یا خروجی قبلی برنامه، به حالت «آپدیت درصدهای اوت‌لت» بروید.")
    log("خواندن لیست درصد اوت‌لت...")
    pct, dup, conflict = read_outlet_percents(pct_path)
    cnt = {}
    for v in pct.values():
        cnt[v] = cnt.get(v, 0) + 1
    log(f"   {len(pct):,} مدل-رنگ در لیست درصد (" + "، ".join(f"{k}٪: {v}" for k, v in sorted(cnt.items())) + ")")
    if dup:
        log(f"   هشدار: {dup} کلید تکراری (اولی استفاده شد)" + (f"؛ {conflict} مورد با درصد متفاوت!" if conflict else ""))
    log("خواندن ListData (ممکن است چند دقیقه طول بکشد)...")
    full = read_list_full(list_path)
    log(f"   {len(full):,} کالا")
    id_codes = [(i, clean(c)) for i, t, c in full]
    rows, total = match_outlet(id_codes, pct)
    log(f"   کالاهای اوت‌لت (درجه ۴) در ListData: {total:,}")
    if not rows:
        raise ValueError("هیچ کالای درجه ۴ (اوت‌لت) در ListData پیدا نشد؛ ورودی را بررسی کنید.")
    default_n = sum(1 for _, _, d in rows if d)
    counts = {}
    for _, p, _ in rows:
        counts[p] = counts.get(p, 0) + 1
    for p in sorted(counts, reverse=True):
        log(f"   گروه {p}٪: {counts[p]:,} کالا")
    if default_n:
        log(f"   {default_n:,} کالای درجه ۴ در لیست درصد نبود و {OUTLET_DEFAULT_PCT}٪ گرفت")
    fn, fn2 = _emit_outlet(out_dir, group_name, full, rows, log)
    return {"file": fn, "listdata_file": fn2, "members": len(rows), "groups": len(counts), "counts": counts,
            "items": len(id_codes), "outlet_total": total, "no_percent": default_n,
            "dup": dup, "conflict": conflict}


# =====================================================================================
#  بخش «موجودی فروشگاه»: افزودن ستون «موجودی فروشگاه» (بر اساس مدل-رنگ) به اکسل «لیست اعلام‌شده حراج»
#  ورودی ۱: اکسل موجودی فروشگاه (ستون‌های model، rang، موجودی؛ چند ردیف برای سایزهای مختلف یک مدل-رنگ)
#  ورودی ۲: اکسل لیست اعلام‌شده حراج (ستون «مدل رنگ» مثل A0611-001)
#  خروجی: همان اکسل با یک ستون تازه بعد از «مدل رنگ»؛ تمام قالب، فرمول‌ها و رنگ‌ها دست‌نخورده می‌مانند
#  (درج ستون در سطح XML انجام می‌شود و ارجاع همه فرمول‌ها، فیلتر، عرض ستون‌ها و شکل بالای جدول جابه‌جا می‌شود)
# =====================================================================================
STOCK_HEADER = "موجودی فروشگاه"
STOCK_SUFFIX = " - با موجودی فروشگاه"


def read_store_stock(path):
    """
    اکسل موجودی فروشگاه -> (جمع موجودی هر مدل-رنگ، موجودی اولین ردیف هر مدل-رنگ، شمارش انبارها، تعداد ردیف، تعداد ردیف نامعتبر)
    کلید = model + «-» + rang (مثل A0611-001) با حروف بزرگ؛ ردیف‌هایی که مدل ۵ حرفی ندارند (کالاهای متفرقه) نادیده‌اند.
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = None
    for r in it:
        names = [clean(v).lower() if v is not None else "" for v in r]
        if ("model" in names or "مدل" in names) and ("rang" in names or "رنگ" in names) and "موجودی" in names:
            header = names
            break
    if header is None:
        wb.close()
        raise ValueError("در اکسل موجودی فروشگاه ستون‌های model، rang و «موجودی» پیدا نشد.")
    c_m = header.index("model") if "model" in header else header.index("مدل")
    c_r = header.index("rang") if "rang" in header else header.index("رنگ")
    c_q = header.index("موجودی")
    c_w = next((header.index(n) for n in ("نامانبار", "انبار") if n in header), None)
    total, first, wh, n, bad = {}, {}, {}, 0, 0
    for r in it:
        if not r or len(r) <= max(c_m, c_r, c_q) or r[c_m] is None or r[c_r] is None:
            continue
        model, rang = clean(r[c_m]).upper(), clean(r[c_r]).upper()
        if not _MODEL_RE.match(model):
            continue
        q = _num_or_none(r[c_q])
        if q is None:
            bad += 1
            continue
        n += 1
        k = model + "-" + rang
        q = int(q) if float(q).is_integer() else q
        total[k] = total.get(k, 0) + q
        first.setdefault(k, q)
        if c_w is not None and len(r) > c_w and r[c_w]:
            wh[str(r[c_w])] = wh.get(str(r[c_w]), 0) + 1
    wb.close()
    if not total:
        raise ValueError("هیچ ردیف معتبری (مدل ۵ حرفی مثل A0611 با رنگ) در اکسل موجودی فروشگاه پیدا نشد.")
    return total, first, wh, n, bad


_REF_RE = re.compile(r"(\$?)([A-Z]{1,3})(\$?)(\d+)")


def _col_num(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def _col_let(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _shift_refs(text, ins):
    """ارجاع‌های A1 داخل متن (فرمول/محدوده) را برای درج ستون در جایگاه ins شیفت می‌دهد؛ متن داخل '...' (نام شیت) دست نمی‌خورد."""
    def fix(seg):
        def rep(m):
            c = _col_num(m.group(2))
            if c >= ins:
                c += 1
            return f"{m.group(1)}{_col_let(c)}{m.group(3)}{m.group(4)}"
        return _REF_RE.sub(rep, seg)
    parts = re.split(r"('(?:[^']|'')*')", text)
    return "".join(p if (i % 2) else fix(p) for i, p in enumerate(parts))


def _first_sheet_path(z):
    wbx = z.read("xl/workbook.xml").decode("utf8")
    rid = re.search(r"<sheet [^>]*r:id=\"([^\"]+)\"", wbx).group(1)
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf8")
    for m in re.finditer(r"<Relationship [^>]*>", rels):
        tag = m.group(0)
        if f'Id="{rid}"' in tag:
            tgt = re.search(r'Target="([^"]+)"', tag).group(1)
            return tgt.lstrip("/") if tgt.startswith("/") else "xl/" + tgt
    raise ValueError("شیت اول فایل پیدا نشد.")


def read_sale_keys(path):
    """اکسل لیست حراج -> (ردیف سرستون، شماره ستون «مدل رنگ» (از ۱)، {ردیف: کلید مدل-رنگ})."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    hdr_row = col = None
    keys = {}
    for n, r in enumerate(ws.iter_rows(values_only=True), start=1):
        if hdr_row is None:
            names = [clean(v) if v is not None else "" for v in r[:40]]
            if "مدلرنگ" in names:
                hdr_row, col = n, names.index("مدلرنگ") + 1
            continue
        if r and len(r) >= col and r[col - 1] is not None:
            keys[n] = clean(r[col - 1]).upper()
    wb.close()
    if hdr_row is None:
        raise ValueError("در اکسل لیست حراج ستون «مدل رنگ» پیدا نشد.")
    return hdr_row, col, keys


def add_stock_column(sale_path, out_path, values, hdr_row, key_col, header=STOCK_HEADER):
    """
    ستون جدید را بلافاصله بعد از ستون «مدل رنگ» درج می‌کند. values = {ردیف: عدد یا None(یعنی #N/A)}.
    تمام سلول‌ها، فرمول‌ها، فیلتر، عرض ستون‌ها و شکل بالای جدول با درج ستون جابه‌جا می‌شوند.
    """
    ins = key_col + 1                           # شماره ستون تازه (از ۱)
    zin = zipfile.ZipFile(sale_path)
    sheet_path = _first_sheet_path(zin)
    s = zin.read(sheet_path).decode("utf8")
    a, b = s.index("<sheetData>"), s.index("</sheetData>")
    head, body, tail = s[:a], s[a:b], s[b:]

    sst = zin.read("xl/sharedStrings.xml").decode("utf8")
    n_si = len(re.findall(r"<si[ >]", sst))
    new_idx = n_si
    sst = re.sub(r'(<sst [^>]*?)count="(\d+)"', lambda m: f'{m.group(1)}count="{int(m.group(2)) + 1}"', sst, 1)
    sst = re.sub(r'uniqueCount="(\d+)"', lambda m: f'uniqueCount="{int(m.group(1)) + 1}"', sst, 1)
    sst = sst.replace("</sst>", f"<si><t>{escape(header)}</t></si></sst>")

    hdr_style = re.search(r'<c r="%s%d" s="(\d+)"' % (_col_let(key_col), hdr_row), body)
    hs = hdr_style.group(1) if hdr_style else "0"
    ds = re.search(r'<c r="%s%d" s="(\d+)"' % (_col_let(key_col), hdr_row + 1), body)
    ds = ds.group(1) if ds else hs
    new_c = _col_let(ins)

    cell_re = re.compile(r'<c r="([A-Z]+)(\d+)"')

    def shift_cell_tags(row_xml):
        def rep(m):
            c = _col_num(m.group(1))
            return f'<c r="{_col_let(c + 1 if c >= ins else c)}{m.group(2)}"'
        row_xml = cell_re.sub(rep, row_xml)

        def frep(m):
            return m.group(1) + _shift_refs(m.group(2), ins) + m.group(3)
        row_xml = re.sub(r"(<f[^>]*>)([^<]*)(</f>)", frep, row_xml)
        row_xml = re.sub(r'(<f[^>]*?\bref=")([^"]+)(")', lambda m: m.group(1) + _shift_refs(m.group(2), ins) + m.group(3), row_xml)
        row_xml = re.sub(r'spans="(\d+):(\d+)"', lambda m: f'spans="{m.group(1)}:{int(m.group(2)) + 1 if int(m.group(2)) >= ins else m.group(2)}"', row_xml)
        return row_xml

    def row_rep(m):
        row_xml = m.group(0)
        rn = int(re.search(r'<row r="(\d+)"', row_xml).group(1))
        if re.match(r"<row [^>]*/>", row_xml):
            return row_xml
        row_xml = shift_cell_tags(row_xml)
        if rn == hdr_row:
            cell = f'<c r="{new_c}{rn}" s="{hs}" t="s"><v>{new_idx}</v></c>'
        elif rn > hdr_row and rn in values:
            v = values[rn]
            cell = (f'<c r="{new_c}{rn}" s="{ds}" t="e"><v>#N/A</v></c>' if v is None
                    else f'<c r="{new_c}{rn}" s="{ds}"><v>{_num(v)}</v></c>')
        else:
            return row_xml
        # جای درج: قبل از اولین سلولی که ستونش بزرگ‌تر از ستون جدید است
        pos = None
        for cm in re.finditer(r'<c r="([A-Z]+)\d+"', row_xml):
            if _col_num(cm.group(1)) > ins:
                pos = cm.start()
                break
        if pos is None:
            pos = row_xml.rindex("</row>")
        return row_xml[:pos] + cell + row_xml[pos:]

    body = re.sub(r"<row [^>]*?(?:/>|>.*?</row>)", row_rep, body, flags=re.S)

    # عرض ستون‌ها
    def cols_fix(m):
        out = []
        for c in re.finditer(r"<col [^>]*/>", m.group(0)):
            tag = c.group(0)
            mn, mx = int(re.search(r'min="(\d+)"', tag).group(1)), int(re.search(r'max="(\d+)"', tag).group(1))
            if mn >= ins:
                mn, mx = mn + 1, min(mx + 1, 16384)
            elif mx >= ins:
                mx = min(mx + 1, 16384)
            tag = re.sub(r'min="\d+"', f'min="{mn}"', tag, 1)
            tag = re.sub(r'max="\d+"', f'max="{mx}"', tag, 1)
            out.append(tag)
        base = next((t for t in out if re.search(r'min="%d"' % key_col, t)), out[0])
        sty = re.search(r'style="(\d+)"', base)
        newcol = f'<col min="{ins}" max="{ins}" width="14.6640625"' + (f' style="{sty.group(1)}"' if sty else "") + ' customWidth="1"/>'
        out.append(newcol)
        out.sort(key=lambda t: int(re.search(r'min="(\d+)"', t).group(1)))
        return "<cols>" + "".join(out) + "</cols>"
    head = re.sub(r"<cols>.*?</cols>", cols_fix, head, count=1, flags=re.S)
    head = re.sub(r'<dimension ref="([^"]+)"', lambda m: f'<dimension ref="{_shift_refs(m.group(1), ins)}"', head, 1)
    head = re.sub(r'<selection ([^>]*)/>', lambda m: "<selection " + re.sub(r'(activeCell|sqref)="([^"]+)"', lambda k: f'{k.group(1)}="{_shift_refs(k.group(2), ins)}"', m.group(1)) + "/>", head)
    tail = re.sub(r'(<autoFilter[^>]*?ref=")([^"]+)(")', lambda m: m.group(1) + _shift_refs(m.group(2), ins) + m.group(3), tail)
    tail = re.sub(r'(<sortState[^>]*?ref=")([^"]+)(")', lambda m: m.group(1) + _shift_refs(m.group(2), ins) + m.group(3), tail)
    tail = re.sub(r'(<sortCondition[^>]*?ref=")([^"]+)(")', lambda m: m.group(1) + _shift_refs(m.group(2), ins) + m.group(3), tail)
    tail = re.sub(r'<filterColumn colId="(\d+)"', lambda m: f'<filterColumn colId="{int(m.group(1)) + 1 if int(m.group(1)) + 1 >= ins else m.group(1)}"', tail)
    if "<mergeCell " in tail or "<conditionalFormatting" in tail or "<dataValidation " in tail:
        raise ValueError("این اکسل ادغام سلول/قالب‌بندی شرطی/اعتبارسنجی دارد که این نسخه از درج ستون پشتیبانی نمی‌کند.")
    new_sheet = head + body + tail

    wbx = zin.read("xl/workbook.xml").decode("utf8")
    wbx = re.sub(r"(<definedName[^>]*>)([^<]*)(</definedName>)", lambda m: m.group(1) + _shift_refs(m.group(2), ins) + m.group(3), wbx)

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            data = zin.read(name)
            if name == sheet_path:
                data = new_sheet.encode("utf8")
            elif name == "xl/sharedStrings.xml":
                data = sst.encode("utf8")
            elif name == "xl/workbook.xml":
                data = wbx.encode("utf8")
            elif name == "xl/calcChain.xml":        # زنجیره محاسبه را اکسل خودش دوباره می‌سازد
                continue
            elif name == "[Content_Types].xml":
                data = re.sub(rb'<Override PartName="/xl/calcChain.xml"[^>]*/>', b"", data)
            elif name == "xl/_rels/workbook.xml.rels":
                data = re.sub(rb'<Relationship [^>]*calcChain[^>]*/>', b"", data)
            elif name.startswith("xl/drawings/drawing") and name.endswith(".xml"):
                t = data.decode("utf8")
                t = re.sub(r"<xdr:col>(\d+)</xdr:col>", lambda m: f"<xdr:col>{int(m.group(1)) + 1 if int(m.group(1)) + 1 >= ins else m.group(1)}</xdr:col>", t)
                t = re.sub(r'textlink="([^"]*)"', lambda m: f'textlink="{_shift_refs(m.group(1), ins)}"', t)
                data = t.encode("utf8")
            zout.writestr(item, data)
    zin.close()


def run_stock(stock_path, sale_path, out_dir, first_row_mode=False, na_as_zero=False, log=print):
    import os
    log("خواندن اکسل موجودی فروشگاه...")
    total, first, wh, n_rows, bad = read_store_stock(stock_path)
    log(f"   {n_rows:,} ردیف موجودی، {len(total):,} مدل-رنگ متفاوت")
    if wh:
        log("   انبارها: " + "، ".join(f"{k} ({v:,} ردیف)" for k, v in wh.items()))
        if len(wh) > 1:
            log("   هشدار: چند انبار در فایل هست؛ موجودی همه انبارها با هم جمع می‌شود")
    if bad:
        log(f"   هشدار: {bad} ردیف با موجودی نامعتبر نادیده گرفته شد")
    log("خواندن لیست اعلام‌شده حراج...")
    hdr_row, key_col, keys = read_sale_keys(sale_path)
    log(f"   {len(keys):,} ردیف در لیست حراج (ستون «مدل رنگ» = ستون {_col_let(key_col)})")
    src = first if first_row_mode else total
    values, hit, miss = {}, 0, 0
    for r, k in keys.items():
        if not k:
            continue
        if k in src:
            values[r] = src[k]
            hit += 1
        else:
            values[r] = 0 if na_as_zero else None
            miss += 1
    log(f"   {hit:,} ردیف موجودی دارند (مدل-رنگ در فایل موجودی پیدا شد) | {miss:,} ردیف در فایل موجودی نبود"
        + (" (۰ نوشته شد)" if na_as_zero else " (مثل نمونه خطا نشان داده شد)"))
    os.makedirs(out_dir, exist_ok=True)
    fn = os.path.join(out_dir, STOCK_HEADER + ".xlsx")
    add_stock_column(sale_path, fn, values, hdr_row, key_col)
    log(f"   ساخته شد: {os.path.basename(fn)}")
    nz = sum(1 for v in values.values() if v)
    return {"file": fn, "rows": len(keys), "hit": hit, "miss": miss, "nonzero": nz,
            "total_stock": sum(v for v in values.values() if v), "mode": "first" if first_row_mode else "sum"}
