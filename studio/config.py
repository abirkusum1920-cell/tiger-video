"""TIGER ভিডিও — সাধারণ সেটিংস।"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ROOT / "out"
STATE = ROOT / "state"
WORK = ROOT / "work"

CHANNEL_NAME = "T.I.G.E.R The Charitable Trust"
SHORT_NAME = "TIGER ট্রাস্ট"
PHONE = "9832899309"
PHONE_BN = "৯৮৩২৮ ৯৯৩০৯"
WEBSITE = "https://abirkusum1920-cell.github.io/tiger-charitable-trust/"
MOTTO = "মানুষের পাশে, মানুষের জন্য।"

# ছবি আর ভিডিওর Drive ফোল্ডার (যে কেউ লিংক দিয়ে দেখতে পারে, শুধু দেখা)
DRIVE_FOLDER = os.environ.get("DRIVE_FOLDER", "1670sFwHShHyj1FDUXAHwYDg3dSiIJrbf").strip()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS", "gemini-flash-latest,gemini-3.5-flash,gemini-flash-lite-latest,gemini-3.5-flash-lite").split(",") if m.strip()]

MALE_VOICE = os.environ.get("MALE_VOICE", "Charon").strip() or "Charon"
VOICES = {
    "male": [("gemini", MALE_VOICE), ("edge", "bn-IN-BashkarNeural")],
    "female": [("gemini", "Kore"), ("edge", "bn-IN-TanishaaNeural")],
}

FPS = 30
FORMATS = {
    # Short: খাড়া, ৪০–৭০ সেকেন্ড
    "short": {"w": 1080, "h": 1920, "min_sec": 40, "max_sec": 70, "scenes": (5, 7), "words": "50 থেকে 70"},
    # বড় ভিডিও: চওড়া, ৫–১০ মিনিট
    "long": {"w": 1920, "h": 1080, "min_sec": 300, "max_sec": 600, "scenes": (30, 44), "words": "650 থেকে 950"},
}

# একটা ছবি/ভিডিও আবার ব্যবহারের আগে কত দিন বিরতি (এর মধ্যে ব্যবহার হলে "পুরোনো" ধরা হয়)
FRESH_DAYS = int(os.environ.get("FRESH_DAYS", "12"))

# ট্রাস্টের স্থায়ী, সত্যি তথ্য (খাতার বাইরে) — AI শুধু এগুলোই ব্যবহার করবে
TRUST_FACTS = [
    "ট্রাস্টের পুরো নাম T.I.G.E.R The Charitable Trust, সিউড়ি, বীরভূম, পশ্চিমবঙ্গ।",
    "২০১৯ সাল থেকে প্রতি শুক্রবার দুপুরে সিউড়ির বেণীমাধব মোড়ের কাছে অসহায় মানুষদের দুপুরের খাবার দেওয়া হয়।",
    "খাবার পুরোপুরি নিরামিষ — মাছ, মাংস, ডিম কোনোদিন হয় না। সাধু, গুরু, বৈষ্ণব আর সব সম্প্রদায়ের মা-বাবারা একসঙ্গে নিরামিষ ভোজন করেন।",
    "জাত-ধর্ম নির্বিশেষে সবাই খেতে পারেন — অসহায় বয়স্ক মানুষ, ভিক্ষুক, সাধু, শিশু।",
    "মাঝে মাঝে বিশেষ পদ হয় — কখনো পনির, কখনো পোস্ত, কখনো দই, মিষ্টি বা পায়েস।",
    "প্রতি থালায় মাত্র ১ টাকার টোকেন নেওয়া হয় (কেন নেওয়া হয় তা তথ্যে নেই — কারণ বানিয়ে বলবে না)।",
    "এই কাজ চলে সাধারণ মানুষের দানে। থালা-বাসন, চেয়ার-টেবিল, ছাউনিও মানুষের দান।",
    "খাবারের পাশাপাশি পোশাক, চশমা, ওষুধ বিতরণ আর গাছ লাগানোর কাজও হয়।",
    "স্বেচ্ছাসেবকরা সামান্য সম্মানী পান।",
    "সাধারণভাবে একজনের খাবারে থালাপিছু ৫০ থেকে ৬০ টাকা খরচ পড়ে। কেউ বাড়তি কিছু খাওয়াতে চাইলে (যেমন পনির, পোস্ত, দই, মিষ্টি বা পায়েস) খরচ সেই অনুযায়ী বাড়ে।",
    "অনেকে টাকার বদলে সরষের তেল, চাল-ডালের মতো জিনিস দিয়েও পাশে থাকেন।",
    "ট্রাস্ট ২০২৩ সালে রেজিস্টার্ড (ভারতীয় ট্রাস্ট আইন ১৮৮২), NGO Darpan-এ নথিভুক্ত।",
    "আয়করে ছাড় (৮০জি)-এর আবেদন জমা আছে, অনুমোদন এখনো আসেনি — তাই দানে আয়কর ছাড় পাওয়া যায় এমন কথা বলা যাবে না।",
    "ট্রাস্টের মূলমন্ত্র: মানুষের পাশে, মানুষের জন্য।",
]
