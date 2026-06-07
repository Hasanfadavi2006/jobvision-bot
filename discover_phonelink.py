# -*- coding: utf-8 -*-
"""
ابزار debug برای پیدا کردن control های Phone Link

اجرا:
    python discover_phonelink.py

اول Phone Link رو دستی باز کن، بعد این رو اجرا کن.
"""
from pywinauto import Desktop

TITLES = ["Phone Link", "Your Phone", "پیوند تلفن", "تلفن شما"]


def main():
    print("🔍 جستجوی پنجره Phone Link...\n")
    found = None
    for title in TITLES:
        try:
            windows = Desktop(backend='uia').windows(title_re=f'.*{title}.*')
            for w in windows:
                if w.is_visible():
                    print(f"✅ پنجره: {w.window_text()}")
                    found = w
                    break
            if found:
                break
        except Exception as e:
            print(f"  err for {title}: {e}")

    if not found:
        print("❌ پنجره Phone Link پیدا نشد. اول دستی بازش کن.")
        return

    print("\n📜 درخت control ها (تا عمق ۳):")
    try:
        found.print_control_identifiers(depth=3)
    except Exception as e:
        print(f"خطا: {e}")


if __name__ == '__main__':
    main()
