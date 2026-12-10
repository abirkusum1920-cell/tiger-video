"""Gemini-র দৈনিক ফ্রি সীমা — এজেন্ট নিজে গুনে রাখে কতবার কোন মডেল চাওয়া হল।

Google কোড দিয়ে বাকি সীমা জানায় না, তাই:
- প্রতিটা সফল অনুরোধ গোনা হয় (state/quota-*.json)
- Google "আজকের সীমা শেষ" বললে সেদিনের সংখ্যাটাই আসল সীমা হিসেবে মনে রাখা হয় (limits_learned)
- দিন বদলায় ক্যালিফোর্নিয়ার মাঝরাতে (Google-এর নিয়ম) = ভারতে দুপুর ১:৩০ (গরমে ১২:৩০)
"""
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")


def _file():
    return Path(os.environ.get("QUOTA_FILE", "state/quota-video.json"))


def pacific_day():
    return datetime.now(PT).strftime("%Y-%m-%d")


def _load(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def is_daily_limit(status, text):
    t = (text or "").lower()
    return status == 429 and ("perday" in t or "per day" in t or "_requests" in t or "requestsperday" in t)


def record(model, status=200, text=""):
    """একটা অনুরোধের ফল লিখে রাখে। কখনো ভিডিও তৈরি আটকাবে না।"""
    try:
        p = _file()
        d = _load(p)
        day = pacific_day()
        if d.get("day") != day:
            d = {"day": day, "counts": {}, "hit": {}, "limits_learned": d.get("limits_learned", {})}
        if status == 200:
            d["counts"][model] = d["counts"].get(model, 0) + 1
        elif is_daily_limit(status, text):
            d["hit"][model] = True
            n = d["counts"].get(model, 0)
            # অন্য workflow-ও একই সীমা খরচ করে, তাই সব ফাইলের মোট দেখে শেখা
            total = n + sum(_load(q).get("counts", {}).get(model, 0) for q in p.parent.glob("quota-*.json")
                            if q != p and _load(q).get("day") == day)
            if total > 0:
                d["limits_learned"][model] = total
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print("  [সীমা-গোনা] লেখা গেল না:", e)


def summary(defaults):
    """সব quota-*.json মিলিয়ে আজকের হিসাব: [{model, used, limit, pct, hit, learned}]"""
    day = pacific_day()
    used, hit, learned = {}, {}, {}
    for q in Path("state").glob("quota-*.json"):
        d = _load(q)
        learned.update({k: max(v, learned.get(k, 0)) for k, v in d.get("limits_learned", {}).items()})
        if d.get("day") != day:
            continue
        for k, v in d.get("counts", {}).items():
            used[k] = used.get(k, 0) + v
        for k, v in d.get("hit", {}).items():
            hit[k] = hit.get(k) or v
    out = []
    for model, (label, default) in defaults.items():
        u = used.get(model, 0)
        lim = learned.get(model) or default
        if not hit.get(model) and model not in learned and u >= lim:
            lim = -(-u * 5 // 4)  # আনুমানিক সীমা ছাড়িয়েও চলছে — তাহলে আসল সীমা আরও বেশি
        pct = 100 if hit.get(model) else min(100, round(100 * u / lim)) if lim else 0
        out.append({"model": model, "label": label, "used": u, "limit": lim, "pct": pct,
                    "hit": bool(hit.get(model)), "learned": model in learned})
    return out


def reset_ist():
    """পরের বার সীমা ভরার সময়, ভারতীয় সময়ে (যেমন '১৩:৩০')"""
    from datetime import timedelta
    now = datetime.now(PT)
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return nxt.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%H:%M")
