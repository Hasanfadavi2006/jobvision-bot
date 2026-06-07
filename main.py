# -*- coding: utf-8 -*-
"""
Main menu — extract -> review -> send
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

import config

ROOT = Path(__file__).parent
VARS_PATH = ROOT / 'sms_vars.json'


def load_vars():
    defaults = {
        'interview_date': 'سه شنبه ۵ خرداد ۱۴۰۵',
        'interview_time': '۱۳ تا ۱۴',
    }
    if VARS_PATH.exists():
        try:
            data = json.loads(VARS_PATH.read_text(encoding='utf-8'))
            defaults.update(data)
        except Exception:
            pass
    return defaults


def save_vars(d):
    VARS_PATH.write_text(
        json.dumps(d, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )


def edit_sms_vars():
    v = load_vars()
    print("\n--- edit interview date / time ---")
    print(f"current date: {v['interview_date']}")
    new_d = input("new date (Enter to keep): ").strip()
    if new_d:
        v['interview_date'] = new_d

    print(f"current time: {v['interview_time']}")
    new_t = input("new time (Enter to keep): ").strip()
    if new_t:
        v['interview_time'] = new_t

    save_vars(v)
    print(f"\n[OK] saved to {VARS_PATH.name}")
    print(f"   date: {v['interview_date']}")
    print(f"   time: {v['interview_time']}")


def show_csv():
    csv_path = ROOT / config.CSV_PATH
    if not csv_path.exists():
        print("(no CSV yet — run extract first)")
        return False
    with open(csv_path, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    print(f"\nCSV currently has {len(rows)} contacts:")
    for i, row in enumerate(rows):
        name = (row.get('name') or '')[:25]
        print(f"  {i+1:>2}. {name:<26s} {row.get('phone',''):<12s}  gender={row.get('gender','')}")
    return len(rows) > 0


def menu():
    v = load_vars()
    print("\n" + "="*60)
    print("  jobvision SMS bot - main menu")
    print(f"  Interview: {v['interview_date']}  |  {v['interview_time']}")
    print("="*60)
    print("  [1] extract resumes from jobvision")
    print("  [2] show current CSV")
    print("  [3] send SMS (manual - you click Send in Phone Link)")
    print("  [4] send SMS (fast - auto Ctrl+Enter, use with care)")
    print("  [5] dry-run (print messages, send nothing)")
    print("  [6] re-compute genders in CSV (no re-extract)")
    print("  [7] edit interview date/time")
    print("  [q] quit")
    print("="*60)
    return input("choice: ").strip().lower()


def run_extract():
    print("\n=== STEP 1: extract resumes ===")
    print(f"(config.TEST_LIMIT = {config.TEST_LIMIT})")
    n = input(f"how many resumes? (Enter for {config.TEST_LIMIT}): ").strip()
    args = [sys.executable, str(ROOT / 'extract_resumes.py')]
    if n:
        args.append(n)
    subprocess.run(args, cwd=str(ROOT))


def run_send(flag=None):
    label = flag if flag else 'manual'
    print(f"\n=== STEP 2: send SMS ({label}) ===")
    args = [sys.executable, str(ROOT / 'send_sms.py')]
    if flag:
        args.append(flag)
    subprocess.run(args, cwd=str(ROOT))


def main():
    while True:
        ans = menu()
        if ans == 'q':
            print("bye")
            break
        elif ans == '1':
            run_extract()
        elif ans == '2':
            show_csv()
        elif ans == '3':
            if show_csv():
                run_send()
        elif ans == '4':
            if show_csv():
                run_send('--fast')
        elif ans == '5':
            if show_csv():
                run_send('--dry')
        elif ans == '6':
            subprocess.run([sys.executable, str(ROOT / 'update_genders.py')], cwd=str(ROOT))
        elif ans == '7':
            edit_sms_vars()
        else:
            print("?")


if __name__ == '__main__':
    main()
