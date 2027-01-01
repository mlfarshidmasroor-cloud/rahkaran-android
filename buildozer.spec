[app]
title = ابزار ایمپورت راهکاران
package.name = rahkaranimport
package.domain = ir.mashhadleather

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,json
version = 1.0

requirements = python3,kivy==2.3.2,filetype,openpyxl,arabic_reshaper,python-bidi==0.4.2,plyer,pyjnius,et_xmlfile

icon.filename = assets/icon.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.build_tools = 34.0.0

# Pin python-for-android to a tagged release instead of buildozer's default
# "master" branch: master currently builds its internal hostpython from
# source as CPython 3.14.2, whose bundled pip is broken inside the venv p4a
# creates for pip-only requirements. v2024.01.21 builds hostpython 3.11.5,
# avoiding that bug, and still enforces NDK>=25 the same as current master.
p4a.branch = v2024.01.21
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# androidx.documentfile.provider.DocumentFile لازم است تا برنامه بتواند
# فایل‌های خروجی را (علاوه بر پوشهٔ داخلیِ همیشگی) در پوشه‌ای که خودِ کاربر
# از طریق انتخاب‌گر اندروید (Storage Access Framework) انتخاب می‌کند هم
# بنویسد.
android.enable_androidx = True
android.gradle_dependencies = androidx.documentfile:documentfile:1.0.1

[buildozer]
log_level = 2
warn_on_root = 0
