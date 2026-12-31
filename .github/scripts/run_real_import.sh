#!/usr/bin/env bash
# این اسکریپت کل مسیر واقعی کاربر را روی ایمولاتور شبیه‌سازی می‌کند:
# باز کردن برنامه -> صفحهٔ قیمت -> انتخاب فایل ListData (انتخاب‌گر واقعی اندروید)
# -> انتخاب فایل قیمت -> زدن «ساخت خروجی» -> بررسی خروجی واقعی روی دستگاه.
# به‌صورت یک اسکریپت جدا اجرا می‌شود (نه خط‌به‌خط داخل YAML) چون android-emulator-runner
# هر خط از «script:» را در یک شل جداگانه اجرا می‌کند و متغیرها بین خط‌ها نمی‌مانند.
set -x
PKG=ir.mashhadleather.rahkaranimport
TAP="python3 .github/scripts/pixel_tap.py"

adb logcat -G 16M || true
adb logcat -c
adb install -r apk/test.apk
adb shell pm grant "$PKG" android.permission.READ_EXTERNAL_STORAGE || true
adb shell pm grant "$PKG" android.permission.WRITE_EXTERNAL_STORAGE || true

echo "---- push synthetic (non-sensitive) test data, same column shape/scale as real files ----"
adb push ci_testdata/aaa_list.xlsx /sdcard/Download/aaa_list.xlsx
adb push ci_testdata/bbb_price.xlsx /sdcard/Download/bbb_price.xlsx

echo "---- first launch (installs/extracts python bundle, can take a while) ----"
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1
sleep 60
adb shell am force-stop "$PKG" || true
sleep 2
adb logcat -c
adb logcat -v threadtime > /tmp/logcat_stream.txt &
LOGCAT_PID=$!

echo "---- second launch ----"
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1
sleep 20
adb shell pidof "$PKG" && echo "STILL RUNNING" || echo "NOT RUNNING (crashed or exited)"

echo "---- go to Price screen ----"
adb shell input tap 160 184
sleep 2
adb exec-out screencap -p > /tmp/screen_price.png || true

echo "---- find & tap the FIRST 'انتخاب فایل' button (ListData step) ----"
Y1=$($TAP /tmp/screen_price.png 160 237 242 255 14 0)
echo "Y1=$Y1"
adb shell input tap 160 "$Y1"
sleep 3
adb exec-out screencap -p > /tmp/screen_picker1.png || true
adb shell input tap 35 55
sleep 2
adb exec-out screencap -p > /tmp/screen_picker1_drawer.png || true
adb shell input tap 100 164
sleep 2
adb exec-out screencap -p > /tmp/screen_downloads1.png || true
echo "---- tap the first grid item (alphabetically first = aaa_list.xlsx) ----"
adb shell input tap 90 290
sleep 3
adb exec-out screencap -p > /tmp/screen_after_pick1.png || true

echo "---- find & tap the SECOND 'انتخاب فایل' button (price-list step) ----"
Y2=$($TAP /tmp/screen_after_pick1.png 160 237 242 255 14 1)
echo "Y2=$Y2"
adb shell input tap 160 "$Y2"
sleep 3
adb exec-out screencap -p > /tmp/screen_picker2.png || true
adb shell input tap 35 55
sleep 2
adb exec-out screencap -p > /tmp/screen_picker2_drawer.png || true
adb shell input tap 100 164
sleep 2
adb exec-out screencap -p > /tmp/screen_downloads2.png || true
echo "---- tap the second grid item (alphabetically second = bbb_price.xlsx); best-guess coordinate, verified from the screenshot afterwards ----"
adb shell input tap 230 290
sleep 3
adb exec-out screencap -p > /tmp/screen_after_pick2.png || true

echo "---- find & tap 'ساخت خروجی' (run) button: last ACCENT-colored band in the fixed bottom bar ----"
Y3=$($TAP /tmp/screen_after_pick2.png 160 37 99 235 32 0 --last)
if [ "$Y3" = "NONE" ]; then
  echo "fallback: ACCENT color drifted (mid-redraw frame); the run button's fixed bottom bar is reliably centered at y=520 across runs"
  Y3=520
fi
echo "Y3=$Y3"
adb shell input tap 160 "$Y3"
sleep 8
adb exec-out screencap -p > /tmp/screen_result.png || true
sleep 7
adb exec-out screencap -p > /tmp/screen_result2.png || true

echo "---- check whether real output files were actually written on-device ----"
adb shell run-as "$PKG" find /data/user/0/"$PKG"/files -iname "*.xlsx" 2>&1 || true
adb shell find /sdcard/Android/data/"$PKG" -iname "*.xlsx" 2>&1 || true

adb logcat -d | tail -n 200
sleep 2
kill "$LOGCAT_PID" || true
sleep 1
cp /tmp/logcat_stream.txt /tmp/logcat_full.txt
echo "========== FILTERED: app / crash / python / error lines =========="
grep -iE "rahkaranimport|python|kivy|FATAL|AndroidRuntime|signal|crash|Traceback|Error|Exception" /tmp/logcat_full.txt | tail -n 400 || true
gzip -k /tmp/logcat_full.txt -c > /tmp/logcat_full.txt.gz
