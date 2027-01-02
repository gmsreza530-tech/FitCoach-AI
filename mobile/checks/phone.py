"""Black-box smoke test with synthetic data on a disposable AOSP device."""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

APP = "ai.gms.fitcoach.preview"


def adb(*args):
    return subprocess.check_output(["adb", *map(str, args)], timeout=75).decode().strip()


def launch():
    adb("shell", "am", "force-stop", APP)
    adb("shell", "am", "start", "-W", "-n", APP + "/.MainActivity")


def norm(text):
    return "".join(c for c in text if c.isalnum())


def current():
    adb("shell", "uiautomator", "dump", "/data/local/tmp/fitcoach-screen.xml")
    root = ET.fromstring(adb("exec-out", "cat", "/data/local/tmp/fitcoach-screen.xml"))
    return [n for n in root.iter("node") if n.get("package") == APP]


def label(node):
    return node.get("text", "") + " " + node.get("content-desc", "")


def find(query, *, checked=None, limit=5):
    nodes = []
    for _ in range(limit):
        try:
            nodes = current()
        except (subprocess.CalledProcessError, ET.ParseError):
            time.sleep(0.6)
            continue
        hits = []
        for node in nodes:
            if checked is not None:
                if node.get("checkable") != "true" or node.get("checked") != str(checked).lower():
                    continue
            if norm(query) in norm(label(node)):
                hits.append(node)
        if hits:
            # Prefer an exact label over a parent that also exposes its children.
            return min(hits, key=lambda n: len(norm(label(n))))
        time.sleep(0.35)
    # Only text from this synthetic test inside the preview app, never system UI.
    raise AssertionError((query, [label(n)[:55] for n in nodes if label(n).strip()][:25]))


def tap(query, checked=None):
    node = find(query, checked=checked)
    x1, y1, x2, y2 = map(int, re.findall(r"-?\d+", node.get("bounds")))
    assert x2 > x1 and y2 > y1, query
    adb("shell", "input", "tap", (x1 + x2) // 2, (y1 + y2) // 2)
    time.sleep(0.45)


def install(path):
    assert "Success" in adb("install", "-r", path)


def test_upgrade(old, legacy_history, new):
    start = "درد یا علامت خطر ندارم، شروع"
    log = "ثبت ست و شروع استراحت"
    finish = "ثبت ست و پایان جلسه"
    home = "بستن جلسه و بازگشت به خانه"
    install(old)
    launch()
    tap(start)
    tap(log)
    tap("پایان استراحت")
    find("ست ۲ از ۳")
    print("0.1.6 offline draft created", flush=True)
    adb("shell", "am", "force-stop", APP)
    install(legacy_history)
    launch()
    find("جلسهٔ ناتمام")
    find("۱ ست از ۳ ثبت شده")
    tap("", checked=False)
    find("", checked=True)
    tap("درد یا علامت خطر ندارم، ادامه")
    find("ست ۲ از ۳")
    print("In-place upgrade, off-by-default consent and draft resume passed", flush=True)
    tap(log)
    tap("پایان استراحت")
    tap(finish)
    find("در سوابق این گوشی ذخیره شد")
    # Cold restart immediately after the save acknowledgement.
    launch()
    find("۳۰ تکرار")
    adb("shell", "am", "force-stop", APP)
    install(new)
    launch()
    find("۳۰ تکرار")
    tap("همهٔ جلسه‌ها")
    tap("پشتیبان و بازیابی")
    find("۱ جلسهٔ کامل")
    find("ذخیرهٔ نسخهٔ پشتیبان")
    find("بازیابی از فایل")
    tap("بازگشت به سوابق")
    tap("بازگشت")
    print("0.1.8 history upgrade and backup entry passed", flush=True)
    tap(start)
    find("دفعهٔ قبل")
    find("۱۰ تکرار")
    tap("افزایش تکرار")
    tap(log)
    find("۱ تکرار بیشتر از دفعهٔ قبل")
    tap("پایان استراحت")
    tap(log)
    tap("پایان استراحت")
    tap(finish)
    find("۳۳ تکرار")
    tap("ویرایش")
    tap("کاهش تکرار")
    tap("ذخیرهٔ تغییرات")
    find("۳۲ تکرار")
    tap(home)
    launch()
    find("۳۲ تکرار")
    tap("همهٔ جلسه‌ها")
    find("۲ جلسه")
    tap("۳۲ تکرار")
    find("جزئیات جلسه")
    tap("حذف این جلسه")
    tap("انصراف")
    find("۳۲ تکرار")
    tap("حذف این جلسه")
    tap("حذف جلسه")
    find("۱ جلسه")
    find("۳۰ تکرار")
    tap("بازگشت")
    print("Summary edit, persisted sets, comparison, cancel and confirmed deletion passed", flush=True)
    tap(start)
    find("دفعهٔ قبل")
    tap("توقف به دلیل درد یا خطر")
    find("جلسه متوقف شد")
    launch()
    tap("", checked=True)
    find("", checked=False)
    tap(start)
    tap(log)
    tap("پایان استراحت")
    tap(log)
    tap("پایان استراحت")
    tap(finish)
    find("ذخیره خاموش است")
    launch()
    tap("همهٔ جلسه‌ها")
    find("۱ جلسه")
    find("۳۰ تکرار")
    print("Stop and disabled history left the earlier record intact", flush=True)


if __name__ == "__main__":
    test_upgrade(*sys.argv[1:])
