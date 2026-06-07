# -*- coding: utf-8 -*-
"""
jobvision-bot config.

To change SMS text, company phone or test limit — edit here.
"""

# --- jobvision ---
JOBS_URL = "https://employer.jobvision.ir/jobs/1373553/applications"

# Default number of resumes to extract (override via CLI arg)
TEST_LIMIT = 3

CSV_PATH = "data/resumes.csv"
BROWSER_PROFILE = "browser_profile"


# --- SMS body ---
# Placeholders:
#   {prefix}         = آقای / خانم / '' (when gender unknown)
#   {last_name}      = family name only
#   {first_name}     = given name only
#   {name}           = full name
#   {interview_date} = comes from sms_vars.json (editable from menu)
#   {interview_time} = comes from sms_vars.json (editable from menu)
SMS_TEMPLATE = """سلام {prefix} {last_name}
رزومه ارسال کرده بودید برای شرکت اکسون (تجهیزات پزشکی)

تهران
منطقه ۲۲
شهرک گلستان
بلوار اقاقیا
پ۶۳

https://www.exonmedical.com
زمان مصاحبه {interview_date}
ساعت {interview_time}
لوکیشن در نرم افزار نشان:

https://nshn.ir/7bvoqQ0xddOL"""

MALE_PREFIX = "آقای"
FEMALE_PREFIX = "خانم"
NEUTRAL_PREFIX = ""  # when gender can't be detected


# --- Phone Link ---
WAIT_AFTER_OPEN = 4
WAIT_AFTER_ACTION = 0.8
WAIT_BEFORE_SEND = 1.0
AUTO_SEND = False  # safety default; you click Send yourself
