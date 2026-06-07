# -*- coding: utf-8 -*-
"""
Extract name, phone, gender from jobvision.ir resumes.

Usage:
    python extract_resumes.py            # use TEST_LIMIT from config
    python extract_resumes.py 5          # first 5
    python extract_resumes.py 5 10       # start at index=10, 5 items
"""
import asyncio
import csv
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

import config
from persian_names import guess_gender_from_name

try:
    from credentials import JOBVISION_EMAIL, JOBVISION_PASSWORD
    HAS_CREDS = True
except ImportError:
    HAS_CREDS = False
    JOBVISION_EMAIL = JOBVISION_PASSWORD = None


PHONE_PATTERN = re.compile(r'(09\d{9})')
PERSIAN_NAME_PATTERN = re.compile(r'^[؀-ۿ\s‌]+$')
PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹'
ARABIC_DIGITS = '٠١٢٣٤٥٦٧٨٩'

ROOT = Path(__file__).parent


def normalize_digits(s):
    """Convert Persian/Arabic digits to ASCII digits."""
    if not s:
        return s
    for i, d in enumerate(PERSIAN_DIGITS):
        s = s.replace(d, str(i))
    for i, d in enumerate(ARABIC_DIGITS):
        s = s.replace(d, str(i))
    return s


def extract_phone_from_text(text):
    """Find Iranian mobile number in normalized text."""
    if not text:
        return None
    text = normalize_digits(text)
    text_clean = re.sub(r'[\s\-\(\)\.]', '', text)
    m = PHONE_PATTERN.search(text_clean)
    return m.group(1) if m else None


async def extract_phone(page):
    """Try multiple strategies to get phone from profile page."""
    # 1. Try tel: link (most reliable when present)
    try:
        tel_locator = page.locator('a[href^="tel:"]')
        cnt = await tel_locator.count()
        for i in range(cnt):
            href = await tel_locator.nth(i).get_attribute('href')
            if href:
                phone = href.replace('tel:', '').strip()
                phone = normalize_digits(phone)
                digits = re.sub(r'\D', '', phone)
                if digits.startswith('98'):
                    digits = '0' + digits[2:]
                if digits.startswith('9') and len(digits) == 10:
                    digits = '0' + digits
                if re.match(r'^09\d{9}$', digits):
                    return digits
    except Exception:
        pass

    # 2. WhatsApp/Telegram links often contain phone
    try:
        for sel in ['a[href*="wa.me"]', 'a[href*="whatsapp"]', 'a[href*="t.me"]']:
            loc = page.locator(sel)
            cnt = await loc.count()
            for i in range(cnt):
                href = await loc.nth(i).get_attribute('href')
                p = extract_phone_from_text(href or '')
                if p:
                    return p
    except Exception:
        pass

    # 3. Body text regex (handles Persian digits)
    try:
        body_text = await page.locator('body').inner_text()
        p = extract_phone_from_text(body_text)
        if p:
            return p
    except Exception:
        pass

    # 4. Last resort: HTML source
    try:
        html = await page.content()
        p = extract_phone_from_text(html)
        if p:
            return p
    except Exception:
        pass

    return None


async def load_all_resume_links(page, target_count, max_iterations=120):
    """Multi-strategy loader. Uses scroll_into_view on last card (works for virtual lists)."""
    all_hrefs = []
    seen = set()

    def add(new_hrefs):
        added = 0
        for h in new_hrefs:
            if h not in seen:
                seen.add(h)
                all_hrefs.append(h)
                added += 1
        return added

    initial = await find_profile_links(page)
    add(initial)
    print(f"[INFO] initial: {len(all_hrefs)} links visible")

    stuck = 0

    for it in range(max_iterations):
        if len(all_hrefs) >= target_count:
            print(f"[INFO] reached target ({target_count})")
            return all_hrefs

        # PRIMARY strategy: scroll the LAST card into view.
        # Playwright auto-detects the right container — works for virtual scroll lists.
        scrolled_card = False
        try:
            loc = page.locator('a[href*="jobvision-profile"]')
            cnt = await loc.count()
            if cnt > 0:
                await loc.nth(cnt - 1).scroll_into_view_if_needed(timeout=4000)
                scrolled_card = True
        except Exception:
            pass

        # Also: scroll every scrollable element to bottom
        try:
            await page.evaluate("""
                () => {
                    const els = document.querySelectorAll('*');
                    for (const el of els) {
                        try {
                            const s = getComputedStyle(el);
                            if ((s.overflowY === 'auto' || s.overflowY === 'scroll')
                                && el.scrollHeight > el.clientHeight + 10) {
                                el.scrollTop = el.scrollHeight;
                            }
                        } catch(e) {}
                    }
                    window.scrollTo(0, document.body.scrollHeight);
                }
            """)
        except Exception:
            pass

        # Mouse wheel for good measure
        try:
            await page.mouse.wheel(0, 3000)
        except Exception:
            pass

        await page.wait_for_timeout(1400)

        added = add(await find_profile_links(page))
        if added > 0:
            print(f"[INFO] +{added} via scroll (total: {len(all_hrefs)})")
            stuck = 0
            continue
        stuck += 1

        # After 2 stuck rounds, also try clicking "more"/"next" buttons
        if stuck == 2:
            click_selectors = [
                'button:has-text("نمایش بیشتر")',
                'button:has-text("بیشتر")',
                'button:has-text("صفحه بعد")',
                'button:has-text("بعدی")',
                'a:has-text("بعدی")',
                'button[class*="next" i]:not([disabled])',
                'a[class*="next" i]',
                'button[aria-label*="next" i]',
            ]
            for sel in click_selectors:
                try:
                    btn = page.locator(sel).last
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click(timeout=3000)
                        await page.wait_for_timeout(1800)
                        new_added = add(await find_profile_links(page))
                        if new_added > 0:
                            print(f"[INFO] +{new_added} via click button (total: {len(all_hrefs)})")
                            stuck = 0
                            break
                except Exception:
                    continue

        if stuck >= 6:
            print(f"[INFO] no more cards loading, stopping at {len(all_hrefs)}")
            return all_hrefs

    return all_hrefs


# Backward compatibility alias
scroll_to_load_more = load_all_resume_links


def load_existing_csv(csv_path):
    """Read existing CSV rows (if file exists)."""
    if not csv_path.exists():
        return []
    try:
        with open(csv_path, encoding='utf-8-sig') as f:
            return list(csv.DictReader(f))
    except Exception as e:
        print(f"[WARN] could not read existing CSV: {e}")
        return []


async def login_if_needed(page, email, password):
    """If on login page, auto-fill credentials."""
    current_url = page.url
    if 'account.jobvision.ir' not in current_url:
        return True

    print("[INFO] login page detected, auto-login...")

    try:
        await page.wait_for_timeout(1500)

        email_input = page.locator('input[type="email"], input[type="text"]').first
        await email_input.wait_for(state='visible', timeout=10000)
        await email_input.fill(email)
        print(f"       email filled: {email}")

        try:
            continue_btn = page.get_by_role('button', name='ادامه').first
            await continue_btn.click()
        except Exception:
            await email_input.press('Enter')

        try:
            await page.wait_for_load_state('networkidle', timeout=10000)
        except Exception:
            pass
        await page.wait_for_timeout(1500)

        pass_input = page.locator('input[type="password"]').first
        await pass_input.wait_for(state='visible', timeout=15000)
        await pass_input.fill(password)
        print("       password filled")

        clicked = False
        for name in ['ورود', 'ادامه', 'تایید', 'تأیید']:
            try:
                btn = page.get_by_role('button', name=name).first
                if await btn.count():
                    await btn.click()
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked:
            await pass_input.press('Enter')

        await page.wait_for_url(
            lambda url: 'account.jobvision.ir' not in url,
            timeout=30000,
        )
        print("[OK]   login successful")
        return True
    except Exception as e:
        print(f"[WARN] auto-login failed: {e}")
        print("       might be captcha/2FA. log in manually in the window.")
        return False


async def extract_one_profile(page):
    """Extract name/phone/gender from profile page."""
    await page.wait_for_load_state('domcontentloaded', timeout=20000)
    await page.wait_for_timeout(2500)

    # Wait for phone area to render (try up to 8 sec)
    try:
        await page.wait_for_function(
            """() => {
                const t = document.body.innerText;
                if (document.querySelector('a[href^="tel:"]')) return true;
                if (/(?:09|۰۹|٠٩)[\\d۰-۹٠-٩]{9}/.test(t)) return true;
                return false;
            }""",
            timeout=8000,
        )
    except Exception:
        pass

    phone = await extract_phone(page)
    body_text = await page.locator('body').inner_text()

    NAME_BLACKLIST = [
        'کارشناس', 'مهندس', 'مدیر', 'رزومه', 'سابقه', 'سوابق',
        'مشخصات', 'اطلاعات', 'تماس', 'فردی', 'دانشگاه', 'تحصیل',
        'تحصیلات', 'مهارت', 'نرم', 'افزار', 'سخت', 'فنی',
        'پروژه', 'افتخار', 'گواهینامه', 'گواهی', 'دوره',
        'گذرانده', 'زبان', 'تخصص', 'سمت', 'شغل', 'شغلی',
        'پیشنهاد', 'درخواست', 'موقعیت', 'شرکت', 'محل', 'سکونت',
        'حقوق', 'دستمزد', 'سن سال', 'متاهل', 'مجرد', 'وضعیت',
        'نظام وظیفه', 'جنسیت', 'بیشتر', 'کمتر',
        'جاب ویژن', 'جاب‌ویژن', 'جابویژن', 'استخدام',
        'منتظر', 'تعیین', 'رد شده', 'تایید', 'بررسی',
    ]

    name = None
    candidates = []
    for sel in ['h1', 'h2', 'h3', '[class*="name" i]', '[class*="title" i]', '[class*="Name" i]']:
        try:
            elems = await page.locator(sel).all()
            for elem in elems[:10]:
                try:
                    if not await elem.is_visible():
                        continue
                    txt = (await elem.inner_text()).strip()
                    if not (4 < len(txt) < 40):
                        continue
                    if not PERSIAN_NAME_PATTERN.match(txt):
                        continue
                    if any(b in txt for b in NAME_BLACKLIST):
                        continue
                    # Section headers often contain "های" (plural marker)
                    if 'های' in txt or 'ها ' in txt or txt.endswith('ها'):
                        continue
                    candidates.append(txt)
                except Exception:
                    continue
        except Exception:
            continue

    if candidates:
        name = max(set(candidates), key=candidates.count)

    if not name:
        try:
            title = await page.title()
            for sep in ['|', '-', '–']:
                if sep in title:
                    cand = title.split(sep)[0].strip()
                    if cand and PERSIAN_NAME_PATTERN.match(cand) and len(cand) < 40:
                        name = cand
                        break
        except Exception:
            pass

    gender = "unknown"

    # 1. Explicit جنسیت field (most reliable when present)
    if "جنسیت" in body_text:
        idx = body_text.find("جنسیت")
        chunk = body_text[idx:idx + 100]
        if any(w in chunk for w in ["زن", "خانم", "Female", "female"]):
            gender = "female"
        elif any(w in chunk for w in ["مرد", "آقا", "Male", "male"]):
            gender = "male"

    # 2. نظام وظیفه only applies to males in Iran
    if gender == "unknown" and "نظام وظیفه" in body_text:
        idx = body_text.find("نظام وظیفه")
        chunk = body_text[idx:idx + 300]
        if any(w in chunk for w in ["انجام شده", "معاف", "مشمول", "کارت پایان", "دارای کارت", "پایان خدمت"]):
            gender = "male"

    # 3. Name-based heuristic (fallback for females and when above fails)
    if gender == "unknown" and name:
        gender = guess_gender_from_name(name)

    return {'name': name, 'phone': phone, 'gender': gender}


async def find_profile_links(page):
    """Find all profile links on the current page."""
    locator = page.locator('a[href*="jobvision-profile"]')
    count = await locator.count()
    hrefs = []
    for i in range(count):
        try:
            href = await locator.nth(i).get_attribute('href')
            if href and href not in hrefs:
                hrefs.append(href)
        except Exception:
            continue
    return hrefs


async def main():
    test_limit = config.TEST_LIMIT
    start_idx = 0
    if len(sys.argv) > 1:
        try:
            test_limit = int(sys.argv[1])
        except ValueError:
            pass
    if len(sys.argv) > 2:
        try:
            start_idx = int(sys.argv[2])
        except ValueError:
            pass

    print(f"\n=== extracting {test_limit} resumes starting at index {start_idx} ===\n")

    profile_dir = ROOT / config.BROWSER_PROFILE
    profile_dir.mkdir(exist_ok=True)

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=False,
            viewport={'width': 1400, 'height': 900},
            args=['--start-maximized'],
        )

        page = context.pages[0] if context.pages else await context.new_page()
        print(f"[NAV]  {config.JOBS_URL}")
        try:
            await page.goto(config.JOBS_URL, wait_until='domcontentloaded')
        except Exception as e:
            print(f"[ERR]  page open failed: {e}")
            return

        await page.wait_for_timeout(2500)

        if HAS_CREDS:
            await login_if_needed(page, JOBVISION_EMAIL, JOBVISION_PASSWORD)
            try:
                if 'applications' not in page.url:
                    print(f"[NAV]  back to {config.JOBS_URL}")
                    await page.goto(config.JOBS_URL, wait_until='domcontentloaded')
                    await page.wait_for_timeout(2000)
            except Exception:
                pass
        else:
            print("[INFO] credentials.py missing, log in manually")

        print("\n" + "="*60)
        print("  DO NOT CLOSE the Chromium window!")
        print("="*60)
        print("[WAIT] waiting for resume links (up to 5 min)...")

        try:
            await page.wait_for_selector(
                'a[href*="jobvision-profile"]',
                timeout=300_000,
                state='attached',
            )
            print("[OK]   applications page ready")
        except Exception as e:
            err_msg = str(e)
            if 'closed' in err_msg.lower() or 'target' in err_msg.lower():
                print("[ERR]  browser was closed. re-run and don't close the window.")
            else:
                print(f"[ERR]  {err_msg}")
            return

        try:
            await page.wait_for_timeout(2000)
        except Exception:
            print("[ERR]  browser closed")
            return

        # Load enough cards via scroll/click/pagination
        target_total = start_idx + test_limit
        print(f"[INFO] loading at least {target_total} cards from list...")
        hrefs = await load_all_resume_links(page, target_total)
        print(f"[INFO] {len(hrefs)} total profile links collected")

        if not hrefs:
            print("[ERR]  no profile links found. selector may have changed.")
            await page.wait_for_timeout(5000)
            await context.close()
            return

        end_idx = min(start_idx + test_limit, len(hrefs))
        target_hrefs = hrefs[start_idx:end_idx]

        results = []
        base_url = "https://employer.jobvision.ir"

        for i, href in enumerate(target_hrefs):
            full_url = href if href.startswith('http') else base_url + href
            print(f"\n--- resume {i + 1}/{len(target_hrefs)} ---")
            print(f"  url:    {full_url}")

            try:
                await page.goto(full_url, wait_until='domcontentloaded', timeout=30000)
                data = await extract_one_profile(page)
                data['url'] = full_url
                print(f"  name:   {data['name']}")
                print(f"  phone:  {data['phone']}")
                print(f"  gender: {data['gender']}")

                if data['phone'] and data['name']:
                    results.append(data)
                else:
                    print(f"  [SKIP] incomplete")
                    # Debug: show snippet around 'موبایل' or 'تماس'
                    try:
                        body_text = await page.locator('body').inner_text()
                        for marker in ['موبایل', 'تماس', 'تلفن']:
                            if marker in body_text:
                                idx = body_text.find(marker)
                                snippet = body_text[max(0, idx-30):idx+120].replace('\n', ' | ')
                                print(f"  [DEBUG] around '{marker}': {snippet}")
                                break
                    except Exception:
                        pass
            except Exception as e:
                print(f"  [ERR]  {e}")

        csv_path = ROOT / config.CSV_PATH
        csv_path.parent.mkdir(exist_ok=True)

        # Merge with existing CSV (don't overwrite)
        existing = load_existing_csv(csv_path)
        existing_urls = {r.get('url') for r in existing if r.get('url')}

        new_rows = [r for r in results if r.get('url') not in existing_urls]
        merged = existing + new_rows

        with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['name', 'phone', 'gender', 'url'])
            writer.writeheader()
            writer.writerows(merged)

        print(f"\n[OK]   {len(new_rows)} new + {len(existing)} existing = {len(merged)} total in CSV")
        print(f"       file: {csv_path}")
        print("[WAIT] browser closing in 5 sec...")
        await page.wait_for_timeout(5000)
        await context.close()


if __name__ == '__main__':
    asyncio.run(main())
