"""T.I.G.E.R AI হিসাব অ্যাপের খাতার সারাংশ।

অ্যাপ নিজে থেকে Drive ফোল্ডারে `tiger-feed*.json` ফাইল রাখে। তাতে থাকে শুধু ভিডিওর জন্য দরকারি তথ্য:
দাতাদের নাম (টাকা ছাড়া), সপ্তাহের মোট দান/খরচ, শুক্রবারের খাবার, প্রকল্প।
কোনো ফোন নম্বর বা কে কত টাকা দিলেন — থাকে না।

গঠন (সব টাকা রুপিতে, পূর্ণসংখ্যা):
{
  "generated_at": "2026-12-10T19:00:00+05:30",
  "week":  {"from","to","donation_total","donation_count","donors":[নাম...],"expense_total",
            "expense_by_category":{খাত: টাকা},"balance"},
  "prev_week": {... একই ...},
  "month": {"month":"2026-12","donation_total","expense_total","balance","fridays","people_fed"},
  "fridays": [{"date","served","menu","cost","per_plate"}],      # নতুন আগে, ১২টা পর্যন্ত
  "recent_donors": [{"name","date","purpose"}],                  # ৬০ দিনের, নতুন আগে
  "projects": [{"name","kind","status","start_date","end_date","beneficiaries","cost","note"}],
  "totals": {"since_start_balance","loan_due"},
  "settings": {"place","friday_count"}
}
"""
import json
import os
import re

import requests

from . import media

# খাতার সারাংশ রাখা হয় Supabase-এর tiger-collection প্রজেক্টের আলাদা টেবিলে (শুধু পড়ার চাবি — এটা গোপন নয়)
SUPA_URL = os.environ.get("FEED_SUPABASE_URL", "https://vtdbiaqelymjrdtajvdc.supabase.co")
SUPA_KEY = os.environ.get("FEED_SUPABASE_KEY", "sb_publishable_hMFryXIeYrHvJZVd1rfb4g_X3w4Xe47")


def from_supabase():
    r = requests.get(f"{SUPA_URL}/rest/v1/tiger_video_feed", timeout=30,
                     params={"select": "data,updated_at", "id": "eq.latest"},
                     headers={"apikey": SUPA_KEY, "Authorization": f"Bearer {SUPA_KEY}"})
    r.raise_for_status()
    rows = r.json()
    if not rows:
        raise RuntimeError("Supabase-এ খাতার তথ্য এখনো আসেনি")
    d = rows[0]["data"]
    if isinstance(d, str):
        d = json.loads(d)
    return d, f"Supabase (আপডেট: {rows[0].get('updated_at', '')[:16]})"

SAMPLE = {
    "generated_at": "TEST",
    "test": True,
    "week": {"from": "2026-11-28", "to": "2026-12-04", "donation_total": 4350, "donation_count": 9,
             "donors": ["রহিম শেখ", "সুমিতা ঘোষ", "অমিত মণ্ডল", "পাপিয়া দাস", "বিশ্বজিৎ সাহা"],
             "expense_total": 5120, "expense_by_category": {"বাজার (চাল-ডাল-সবজি)": 3600, "গ্যাস ও জ্বালানি": 900,
                                                            "স্বেচ্ছাসেবক সম্মানী": 620}, "balance": -770},
    "prev_week": {"from": "2026-11-21", "to": "2026-11-27", "donation_total": 3900, "donation_count": 7,
                  "donors": [], "expense_total": 4980, "expense_by_category": {}, "balance": -1080},
    "month": {"month": "2026-12", "donation_total": 4350, "expense_total": 5120, "balance": -770,
              "fridays": 1, "people_fed": 205},
    "fridays": [{"date": "2026-12-04", "served": 205, "menu": "ভাত, ডাল, আলু-পটলের তরকারি", "cost": 4500,
                 "per_plate": 22},
                {"date": "2026-11-27", "served": 198, "menu": "খিচুড়ি, বেগুনি", "cost": 4300, "per_plate": 22}],
    "recent_donors": [{"name": n, "date": "2026-12-0" + str(4 - i % 4), "purpose": "শুক্রবারের খাবার"}
                      for i, n in enumerate(["রহিম শেখ", "সুমিতা ঘোষ", "অমিত মণ্ডল", "পাপিয়া দাস", "বিশ্বজিৎ সাহা"])],
    "projects": [{"name": "শীতের কম্বল বিতরণ", "kind": "পোশাক বিতরণ", "status": "চলছে", "start_date": "2026-12-01",
                  "end_date": "", "beneficiaries": 0, "cost": 0, "note": ""}],
    "totals": {"since_start_balance": -2300, "loan_due": 3000},
    "settings": {"place": "সিউড়ি", "friday_count": 200},
    "donations": [
        {"donor_id": "test1", "name": "রহিম শেখ", "date": "2026-11-30", "amount": 11000, "purpose": "শুক্রবারের খাবার", "full_sponsor": True},
        {"donor_id": "test2", "name": "সুমিতা ঘোষ", "date": "2026-12-02", "amount": 1000, "purpose": "সাধারণ দান", "full_sponsor": False},
        {"donor_id": "test3", "name": "অমিত মণ্ডল", "date": "2026-12-03", "amount": 500, "purpose": "শুক্রবারের খাবার", "full_sponsor": False},
        {"donor_id": "test4", "name": "পাপিয়া দাস", "date": "2026-12-01", "amount": 2000, "purpose": "পোশাক", "full_sponsor": False},
    ],
}


def load(test=False):
    """ফেরত: (feed dict, উৎসের বর্ণনা)।"""
    if test:
        return SAMPLE, "পরীক্ষার নমুনা তথ্য"
    path = os.environ.get("FEED_FILE", "").strip()
    if path and os.path.exists(path):
        return json.load(open(path, encoding="utf-8")), path
    try:
        return from_supabase()
    except Exception as e:
        print(f"  [খাতা] Supabase থেকে পাওয়া গেল না ({str(e)[:150]}) — Drive-এ খোঁজা হচ্ছে")
    files = [f for f in media.list_folder() if not f["folder"] and re.match(r"tiger-feed.*\.json$", f["name"], re.I)]
    if not files:
        raise RuntimeError("Drive ফোল্ডারে খাতার তথ্য (tiger-feed.json) পাওয়া যায়নি। "
                           "T.I.G.E.R AI হিসাব অ্যাপটা একবার খুলুন — অ্যাপ নিজে থেকে তথ্য পাঠাবে।")
    best = None
    for f in sorted(files, key=lambda x: x["name"], reverse=True)[:6]:
        try:
            d = json.loads(media.download_text(f["id"]))
            if best is None or str(d.get("generated_at", "")) > str(best[0].get("generated_at", "")):
                best = (d, f["name"])
        except Exception as e:
            print(f"  [খাতা] {f['name']} পড়া গেল না: {e}")
    if not best:
        raise RuntimeError("খাতার তথ্যের ফাইল পড়া গেল না")
    return best


EXPENSE_KEYS = {"expense_total", "expense_by_category", "balance", "cost", "per_plate", "since_start_balance",
                "loan_due"}


def _strip(x):
    """খরচ-সংক্রান্ত সব সংখ্যা বাদ — জিনিসের দান (তেল, চাল-ডাল) খাতায় ওঠে না, তাই খাতার খরচ আসল খরচ নয়।"""
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k not in EXPENSE_KEYS}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


def summary_bn(feed):
    """AI-এর জন্য খাতার তথ্য — খরচের অঙ্ক ছাড়া।"""
    keep = {k: feed.get(k) for k in ("week", "prev_week", "current_week", "month", "fridays", "recent_donors",
                                     "projects", "settings")}
    return json.dumps(_strip(keep), ensure_ascii=False, indent=1)


def last_friday(feed):
    fr = [f for f in feed.get("fridays") or [] if f.get("date")]
    return fr[0] if fr else None


def week_donors(feed, limit=40):
    names = list((feed.get("week") or {}).get("donors") or [])
    if not names:  # এই সপ্তাহে কেউ না থাকলে সাম্প্রতিক দাতারা
        names = [d["name"] for d in feed.get("recent_donors") or []]
    seen, out = set(), []
    for n in names:
        n = (n or "").strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out[:limit]
