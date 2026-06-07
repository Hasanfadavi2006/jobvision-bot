# -*- coding: utf-8 -*-
"""
Send SMS via Windows `sms:` URI scheme.

Windows opens the default messaging app (Phone Link) with the recipient
and message body pre-filled. User just clicks Send.

Usage:
    python send_sms.py            # interactive
    python send_sms.py --dry      # only print messages, send nothing
    python send_sms.py --fast     # auto-press Ctrl+Enter after opening (use with care)
"""
import csv
import json
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import pyperclip
import pyautogui

import config

ROOT = Path(__file__).parent
VARS_PATH = ROOT / 'sms_vars.json'


def load_sms_vars():
    defaults = {
        'interview_date': 'سه شنبه ۵ خرداد ۱۴۰۵',
        'interview_time': '۱۳ تا ۱۴',
    }
    if VARS_PATH.exists():
        try:
            data = json.loads(VARS_PATH.read_text(encoding='utf-8'))
            defaults.update(data)
        except Exception as e:
            print(f"[WARN] could not load {VARS_PATH}: {e}")
    return defaults


def open_sms(phone, body):
    """Open Phone Link compose window with recipient and body pre-filled."""
    if phone.startswith('0'):
        intl = '+98' + phone[1:]
    elif phone.startswith('+'):
        intl = phone
    else:
        intl = '+98' + phone

    encoded = urllib.parse.quote(body, safe='')
    uri = f"sms:{intl}?body={encoded}"
    subprocess.Popen(['cmd', '/c', 'start', '', uri], shell=False)


def determine_prefix(gender):
    return {
        'male': config.MALE_PREFIX,
        'female': config.FEMALE_PREFIX,
    }.get(gender, config.NEUTRAL_PREFIX)


def build_sms(name, gender):
    prefix = determine_prefix(gender)
    parts = (name or '').split()
    first_name = parts[0] if parts else ''
    last_name = parts[-1] if parts else ''
    sms_vars = load_sms_vars()
    body = config.SMS_TEMPLATE.format(
        prefix=prefix,
        name=name or '',
        first_name=first_name,
        last_name=last_name,
        interview_date=sms_vars.get('interview_date', ''),
        interview_time=sms_vars.get('interview_time', ''),
    )
    # collapse multiple spaces but preserve newlines
    lines = []
    for line in body.split('\n'):
        while '  ' in line:
            line = line.replace('  ', ' ')
        lines.append(line.strip())
    return '\n'.join(lines).strip()


def main():
    args = [a.lower() for a in sys.argv[1:]]
    dry_run = '--dry' in args
    fast = '--fast' in args

    csv_path = ROOT / config.CSV_PATH
    if not csv_path.exists():
        print(f"[ERROR] {csv_path} not found. Run extract_resumes.py first.")
        return

    with open(csv_path, encoding='utf-8-sig') as f:
        rows = [r for r in csv.DictReader(f) if r.get('phone')]

    if not rows:
        print("[ERROR] CSV is empty or has no phones")
        return

    print(f"\n{len(rows)} contacts loaded from CSV:")
    for i, row in enumerate(rows):
        name_disp = (row.get('name') or '')[:25]
        print(f"  {i+1:>2}. {name_disp:<26s} {row['phone']:<12s}  gender={row['gender']}")

    if dry_run:
        print("\n--- DRY RUN: showing messages only ---\n")
        for row in rows:
            body = build_sms(row['name'], row['gender'])
            print(f"\n=== to: {row['name']} | {row['phone']} ===")
            print(body)
        print("\nDone (dry run).")
        return

    # --fast only truly auto-sends when config.AUTO_SEND is True. With the
    # safety default (AUTO_SEND=False) it just opens each message and waits for
    # you to click Send — matching the behaviour documented in README.
    auto_send = fast and config.AUTO_SEND
    if fast and not config.AUTO_SEND:
        print("\n[SAFETY] --fast requested but config.AUTO_SEND is False -> "
              "messages will be opened, but you click Send yourself.")
    mode_desc = ("FAST (auto-send via Ctrl+Enter)" if auto_send
                 else "MANUAL (you click Send)")
    print(f"\nMode: {mode_desc}")
    print("How it works:")
    print("  1. Script opens Phone Link with recipient + message pre-filled")
    if auto_send:
        print("  2. After 3 sec, script presses Ctrl+Enter to send")
    else:
        print("  2. You click the Send button in Phone Link")
        print("  3. Come back here, press Enter for next")

    confirm = input(f"\nStart sending to {len(rows)} contacts? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Cancelled.")
        return

    sent = 0
    skipped = 0
    failed = 0

    for i, row in enumerate(rows):
        body = build_sms(row['name'], row['gender'])
        phone = row['phone']
        name = row['name']

        print(f"\n{'='*60}")
        print(f"  [{i+1}/{len(rows)}]  to: {name}  |  {phone}")
        print(f"{'='*60}")
        print(body)
        print(f"{'='*60}")

        if not auto_send:
            ans = input("\n[y] open  [s] skip  [q] quit  >>> ").strip().lower()
            if ans == 'q':
                print("Stopped by user.")
                break
            if ans == 's':
                skipped += 1
                continue
            if ans != 'y':
                skipped += 1
                continue

        try:
            open_sms(phone, body)
        except Exception as e:
            print(f"[ERROR] could not open sms URI: {e}")
            failed += 1
            continue

        if auto_send:
            print("  ... waiting 3 sec, then pressing Ctrl+Enter")
            time.sleep(3)
            try:
                pyautogui.hotkey('ctrl', 'enter')
                sent += 1
                time.sleep(1.5)
            except Exception as e:
                print(f"[WARN] could not auto-send: {e}")
                failed += 1
        else:
            print("\n>>> Phone Link should now show compose window with message ready.")
            print(">>> Click the Send button in Phone Link.")
            ans = input("[Enter] sent, next  |  [c] copy body to clipboard  |  [q] quit  >>> ").strip().lower()
            if ans == 'q':
                print("Stopped by user.")
                break
            if ans == 'c':
                pyperclip.copy(body)
                print("  Body copied to clipboard. Paste in Phone Link if needed.")
                input("  Press Enter when done... ")
            sent += 1

    print(f"\n{'='*60}")
    print(f"  SUMMARY")
    print(f"  Sent:    {sent}")
    print(f"  Skipped: {skipped}")
    print(f"  Failed:  {failed}")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
