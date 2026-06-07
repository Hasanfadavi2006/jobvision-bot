# -*- coding: utf-8 -*-
"""
Re-compute gender column in data/resumes.csv from names.
Use this after updating persian_names.py to fix existing CSV
without re-running the full extract.
"""
import csv
from pathlib import Path

import config
from persian_names import guess_gender_from_name

ROOT = Path(__file__).parent


def main():
    csv_path = ROOT / config.CSV_PATH
    if not csv_path.exists():
        print(f"[ERROR] {csv_path} not found")
        return

    with open(csv_path, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else ['name', 'phone', 'gender', 'url']

    changed = 0
    unknowns = []
    for row in rows:
        old = row.get('gender', 'unknown')
        # only override if old was unknown — keep existing male/female from نظام وظیفه/جنسیت
        if old == 'unknown':
            new = guess_gender_from_name(row.get('name', ''))
            if new != old:
                row['gender'] = new
                changed += 1
                if new == 'unknown':
                    unknowns.append(row.get('name', ''))
        else:
            if old == 'unknown':
                unknowns.append(row.get('name', ''))

    # final scan for still-unknowns
    final_unknowns = [r.get('name', '') for r in rows if r.get('gender') == 'unknown']

    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[OK] updated {changed} rows")
    print(f"[INFO] {len(final_unknowns)} names still unknown:")
    for n in final_unknowns:
        print(f"   - {n}")
    if final_unknowns:
        print("\n  → add their first names to persian_names.py if you want")


if __name__ == '__main__':
    main()
