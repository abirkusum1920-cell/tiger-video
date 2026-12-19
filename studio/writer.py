"""খাতার আসল তথ্য থেকে ভিডিওর গল্প (বাংলা স্ক্রিপ্ট), শিরোনাম আর বর্ণনা।"""
import json
import random

from . import notes as notesmod, review, config, feed as feedmod, gemini
from . import media
from .media import bn_date, bn_num

# কোন ধরনের গল্প — পালা করে, যাতে রোজ একই কথা না হয়
ANGLES = {
    "short": {
        "friday": "গত শুক্রবারের খাবার বিতরণের গল্প: কতজন খেলেন, কী রান্না হল — তারপর দানের ডাক।",
        "donors": "এই সপ্তাহের দাতাদের প্রতি কৃতজ্ঞতা — তাঁদের দানেই চলছে শুক্রবারের খাবার। অন্যদেরও এগিয়ে আসার ডাক।",
        "week": "গত সপ্তাহের কাজের খবর: কতজন দাতা পাশে দাঁড়ালেন, মোট কত দান এল, কতজন খেলেন — আর সামনের শুক্রবারের জন্য সাহায্যের ডাক।",
        "plate": "একটা থালার গল্প: থালাপিছু ৫০–৬০ টাকায় একজন অসহায় মানুষের একবেলার পেট ভরা খাবার — আপনি চাইলে একজনের, দশজনের বা পুরো একটা শুক্রবারের খাবার দিতে পারেন।",
        "why": "কেন এই কাজ: ২০১৯ থেকে প্রতি শুক্রবার বেণীমাধব মোড়ের কাছে অসহায় মানুষের মুখে খাবার তুলে দেওয়ার কথা।",
        "project": "চলতি বা শেষ হওয়া একটা প্রকল্পের কথা (পোশাক, চশমা-ওষুধ, গাছ লাগানো) — কী হল, কতজন উপকার পেলেন।",
    },
    "long": {
        "week_story": "গত সপ্তাহের পুরো গল্প: শুক্রবারের খাবার (কতজন, কী মেনু), দাতাদের ধন্যবাদ, মোট কত দান এল, "
                      "একটা থালার খরচ (৫০–৬০ টাকা), সামনের শুক্রবারের জন্য সাহায্যের ডাক।",
        "journey": "২০১৯ থেকে আজ পর্যন্ত পথচলা: কীভাবে প্রতি শুক্রবার খাবার দেওয়া চলছে, কারা খেতে আসেন, ১ টাকার টোকেন, "
                   "সাধারণ মানুষের দানে কীভাবে চলে — সঙ্গে সাম্প্রতিক শুক্রবারগুলোর আসল সংখ্যা।",
        "month": "এই মাসের কাজ: কটা শুক্রবার, মোট কতজন খেলেন, কতজন দাতা পাশে দাঁড়ালেন, কত দান এল — আর সামনের শুক্রবারগুলোর জন্য সাহায্যের ডাক।",
        "project_story": "ট্রাস্টের অন্য প্রকল্পগুলোর কথা (পোশাক, চশমা-ওষুধ, গাছ লাগানো ইত্যাদি) — কী হয়েছে, কী চলছে, কতজন উপকার পেলেন।",
        "people": "যাঁরা শুক্রবার খেতে আসেন — অসহায় বয়স্ক মানুষ, ভিক্ষুক, সাধু, শিশু — তাঁদের জীবনে একবেলা গরম খাবারের মানে কী "
                  "(সাধারণভাবে বলা, কোনো নাম বা বানানো ঘটনা নয়), সঙ্গে আসল সংখ্যা আর দানের ডাক।",
    },
}


def eligible(kind, angle, feed):
    w = feed.get("week") or {}
    if angle in ("friday", "plate"):
        f = feedmod.last_friday(feed)
        return bool(f and (f.get("served") or f.get("cost")))
    if angle == "donors":
        return bool(feedmod.week_donors(feed))
    if angle in ("week", "week_story"):
        return bool(w.get("donation_total") or w.get("expense_total"))
    if angle in ("project", "project_story"):
        return bool(feed.get("projects"))
    if angle == "month":
        return bool((feed.get("month") or {}).get("donation_total") or (feed.get("month") or {}).get("expense_total"))
    return True


def choose_angle(kind, feed, recent, forced=""):
    if forced and forced in ANGLES[kind]:
        return forced
    opts = [a for a in ANGLES[kind] if eligible(kind, a, feed)]
    fresh = [a for a in opts if a not in recent[-(len(ANGLES[kind]) - 1):]]
    return (fresh or opts or list(ANGLES[kind]))[0]


RULES = """খুব জরুরি নিয়ম:
১. সব কথা সহজ, আন্তরিক পশ্চিমবঙ্গের বাংলায়। আবেগ থাকবে, কিন্তু ভিক্ষা চাওয়ার মতো নয় — সম্মানের সঙ্গে।
২. সংখ্যা, নাম, তারিখ, মেনু — শুধু নিচের 'খাতার তথ্য' আর 'ট্রাস্টের তথ্য' থেকে। কোনো সংখ্যা, নাম, ঘটনা, উক্তি, বা কারো জীবনের গল্প নিজে বানাবে না।
   তথ্য না থাকলে সেই বিষয়ে কথাই বলবে না।
৩. দাতাদের কে কত টাকা দিলেন — কখনো বলবে না। শুধু নাম, আর সপ্তাহের মোট দান বলা যায়।
৪. আয়করে ছাড় (৮০জি) পাওয়া যায় — এমন কথা কখনো বলবে না।
৫. টাকার অঙ্ক বাংলা অঙ্কে লিখবে (যেমন ৪,৩৫০ টাকা)। ফোন নম্বর লিখবে ঠিক এভাবে: ৯৮৩২৮ ৯৯৩০৯।
৬. কথাগুলো কণ্ঠে পড়া হবে — তাই ছোট ছোট বাক্য, স্বাভাবিক কথ্য ভঙ্গি। কোনো ইমোজি, # বা * নয়।
৭. প্রথম বাক্যটা এমন হবে যাতে দর্শক থেমে দেখেন (মন ছুঁয়ে যাওয়া প্রশ্ন বা দৃশ্য)।
৮. 'সিউড়ি' বলবে; সাঁইথিয়ার কথা বলবে না।
৯. খরচের কোনো মোট অঙ্ক, খাত অনুযায়ী খরচ, ঘাটতি বা ব্যালান্স — কখনো বলবে না (জিনিসের দান খাতায় ওঠে না, তাই খাতার খরচ আসল খরচ নয়)।
১২. মেনু ঠিক যেমন খাতায় লেখা, তেমনই বলবে — কোনো পদ যোগ করবে না, পদের নাম বদলাবে না, বিশেষণ দিয়ে নতুন জিনিস বানাবে না।
১১. মাছ, মাংস, ডিমের কথা কখনো বলবে না — এখানে খাবার সবসময় নিরামিষ। বিশেষ পদের উদাহরণ দিতে হলে শুধু পনির, পোস্ত, দই, মিষ্টি, পায়েস।
১০. প্রতিটা ভিডিওতে অন্তত একবার বলবে: সাধারণভাবে একটা থালায় ৫০ থেকে ৬০ টাকা খরচ পড়ে; কেউ বাড়তি কিছু খাওয়াতে চাইলে খরচ সেই অনুযায়ী বাড়ে।
১৩. যাঁরা খেয়েছেন বা যাঁরা দান করেছেন — তাঁদের মনের ভাব, কান্না, হাসি, আশীর্বাদ বা কৃতজ্ঞতার কথা তথ্যে না থাকলে বানাবে না।
১৪. "ঐতিহাসিক", "অভূতপূর্ব", "অঝোর ধারায়" ধরনের বাড়াবাড়ি শব্দ নয়। প্রতিটা শব্দের বানান ঠিক হবে — অর্থহীন বা ভুল শব্দ নয়।"""


def _span(w):
    w = w or {}
    if not w.get("from"):
        return "তারিখ নেই"
    return f"{bn_date(w['from'], False)} থেকে {bn_date(w['to'], False)}"


def _prompt(kind, angle, feed, donor_names, donor_secs, photo_notes=()):
    f = config.FORMATS[kind]
    lo, hi = f["scenes"]
    lf = feedmod.last_friday(feed)
    served = (lf or {}).get("served") or 0
    donor_part = ""
    if donor_names:
        donor_part = f"""
"donor_praise": দাতাদের ধন্যবাদ — ছোট্ট (প্রায় {donor_secs} সেকেন্ড, {int(donor_secs * 2.1)} শব্দের মধ্যে, বেশি নয়)।
   এই সময় পর্দায় কাজের ছবি চলবে, আর দাতাদের নাম/ছবি দেখানো হবে: {", ".join(donor_names)}।
   শুধু এটুকু: নামগুলো (নিচের নিয়মে), এক লাইনে আন্তরিক ধন্যবাদ, এক লাইনে সবাইকে এগিয়ে আসার অনুরোধ। লম্বা প্রশংসা নয়।
   {"নামগুলো কণ্ঠে বলতে পারো।" if len(donor_names) <= 6 else "সব নাম কণ্ঠে বলার দরকার নেই, 'এই সপ্তাহের সব দাতা' বলে সম্মান জানাও।"}
   দাতাদের সম্পর্কে নাম ছাড়া আর কিছু বানাবে না।"""
    return f"""তুমি T.I.G.E.R The Charitable Trust (সিউড়ি, বীরভূম)-এর জন্য একটা {'Short (খাড়া, ৪০–৭০ সেকেন্ড)' if kind == 'short' else 'বড় ভিডিও (৫–১০ মিনিট)'}-এর
কণ্ঠের স্ক্রিপ্ট লিখছ। ভিডিওতে ট্রাস্টের নিজের তোলা ছবি আর ভিডিও দেখানো হবে, পর্দায় কোনো লেখা থাকবে না — সব কথা কণ্ঠে।

এবারের বিষয়: {ANGLES[kind][angle]}

{RULES}

{review.lessons_text()}

ট্রাস্টের তথ্য:
{chr(10).join('- ' + x for x in config.TRUST_FACTS)}

খাতার তথ্য (আসল, T.I.G.E.R AI হিসাব অ্যাপ থেকে; টাকা রুপিতে):
{feedmod.summary_bn(feed)}

সময় বোঝার নিয়ম: আজ {bn_date(media.today_ist())}। ট্রাস্টের সপ্তাহ শনিবার থেকে শুক্রবার।
"week" = সবচেয়ে সাম্প্রতিক পুরো সপ্তাহ ({_span(feed.get("week"))}), "prev_week" = তার আগের সপ্তাহ, "current_week" = চলতি সপ্তাহ (এখনো শেষ হয়নি)।
তারিখ ধরে ঠিক শব্দ বলবে — যেমন "গত শুক্রবার", "গত সপ্তাহে"। তথ্য পুরোনো হলে তারিখ উল্লেখ করে বলবে, "এই সপ্তাহে" বলবে না।
{notesmod.prompt_part(photo_notes)}

শুধু একটা JSON দাও:
{{
"title": শিরোনাম (৫০–৯০ অক্ষর, বাংলায়, মন ছোঁয়া, সত্যি; শেষে ' | TIGER ট্রাস্ট, সিউড়ি'),
"thumb_text": থাম্বনেইলের বড় লেখা (৩–৬ শব্দ),
"description": বর্ণনা (৩–৬ লাইন, এই ভিডিওতে যা বলা হয়েছে তার সারাংশ; খরচের অঙ্ক নয়),
"tags": ১০–১৫টা ট্যাগ (বাংলা আর ইংরেজি মিশিয়ে; যেমন সিউড়ি, বীরভূম, দান, Suri, charity),
"scenes": মূল গল্প, {lo}–{hi}টা দৃশ্য। প্রতিটা: {{"text": কণ্ঠের কথা ({'১–২ বাক্য' if kind == 'short' else '২–৩ বাক্য'}), "mood": "emotional" বা "hopeful" বা "uplifting"}}।
   মোট কথা {f['words']} শব্দ (শেষের দানের ডাক আর দাতাদের অংশ বাদে)।{donor_part}
"closing": একেবারে শেষের কথা (৩–৪ বাক্য): থালাপিছু ৫০–৬০ টাকার কথা, স্পষ্ট করে দান করার অনুরোধ, {'পরের শুক্রবারের ' + bn_num(served) + ' জনের থালার কথা মনে করিয়ে, ' if served else ''}দান করতে ফোন বা PhonePe নম্বর ৯৮৩২৮ ৯৯৩০৯,
   আর পেজ/চ্যানেল ফলো করার অনুরোধ। শেষ বাক্য: "মানুষের পাশে, মানুষের জন্য।"
}}"""


def write(kind, angle, feed, donor_names=(), donor_secs=0, photo_notes=()):
    donor_names = list(donor_names)
    photo_notes = list(photo_notes)
    try:
        text, _ = gemini.generate(_prompt(kind, angle, feed, donor_names, donor_secs, photo_notes), json_mode=True,
                                  temperature=0.85, rounds=4)
        s = gemini.parse_json(text)
        scenes = [{"text": str(x.get("text", "")).strip(), "mood": x.get("mood", "hopeful"),
                   **({"photo": notesmod.scene_photo(x, photo_notes)} if notesmod.scene_photo(x, photo_notes) else {})}
                  for x in s.get("scenes") or [] if isinstance(x, dict) and str(x.get("text", "")).strip()]
        lo = config.FORMATS[kind]["scenes"][0]
        if len(scenes) < max(4, lo - 3):
            raise ValueError(f"দৃশ্য খুব কম ({len(scenes)})")
        closing = str(s.get("closing") or "").strip()
        if "৯৮৩২৮" not in closing and "9832899309" not in closing.replace(" ", ""):
            closing = fixed_closing(feed)
        if "ফলো" not in closing:  # পেজ ফলো করার অনুরোধ বাধ্যতামূলক
            closing = closing + " পেজটা ফলো করুন।"
        if "৫০" not in closing:  # থালাপিছু খরচের কথা প্রতিটা ভিডিওতে থাকবেই
            closing = PLATE_LINE + " " + closing
        out = {"title": str(s.get("title") or "").strip(), "thumb_text": str(s.get("thumb_text") or "").strip(),
               "description": str(s.get("description") or "").strip(), "tags": [str(t) for t in s.get("tags") or []],
               "scenes": scenes, "closing": closing, "writer": "gemini"}
        if donor_names:
            dp = str(s.get("donor_praise") or "").strip()
            if not dp or len(dp.split()) > max(22, donor_secs * 2.6):
                dp = donor_template(donor_names, feed)  # খুব লম্বা হলে Short-এর সময় ছাড়িয়ে যায়
            out["donor_praise"] = dp
        if kind == "short":
            out["closing"] = short_closing(feed)  # Short-এ সময় কম — শেষের ডাক ছোট ও নির্দিষ্ট
        notesmod.ensure_said(out["scenes"], photo_notes)
        out = review.check(out, feedmod.summary_bn(feed) + ("\nদাতাদের নাম: " + ", ".join(donor_names) if donor_names else "")
                           + notesmod.facts_part(photo_notes), kind)
        if "৯৮৩২৮" not in out["closing"]:
            out["closing"] = fixed_closing(feed)
        if "৫০" not in out["closing"]:
            out["closing"] = PLATE_LINE + " " + out["closing"]
        return finish(out, kind, angle, feed)
    except Exception as e:
        print(f"  [গল্প] AI দিয়ে লেখা হল না ({str(e)[:200]}) — খাতার তথ্য দিয়ে তৈরি সহজ গল্প ব্যবহার হচ্ছে")
        return finish(template(kind, angle, feed, donor_names, photo_notes), kind, angle, feed)


PLATE_LINE = "সাধারণভাবে একটা থালায় ৫০ থেকে ৬০ টাকা খরচ পড়ে, বাড়তি কিছু খাওয়াতে চাইলে সেই অনুযায়ী বাড়ে।"


def short_closing(feed):
    lf = feedmod.last_friday(feed)
    served = (lf or {}).get("served")
    return (PLATE_LINE + " "
            + (f"আসছে শুক্রবার আবার প্রায় {bn_num(served)} জনের থালা ভরাতে দান করুন — " if served else "আসছে শুক্রবারের থালা ভরাতে দান করুন — ")
            + f"ফোন বা PhonePe {config.PHONE_BN}। পেজটা ফলো করুন। মানুষের পাশে, মানুষের জন্য।")


def fixed_closing(feed):
    lf = feedmod.last_friday(feed)
    served = (lf or {}).get("served")
    s = ("একটা থালায় খরচ ৫০ থেকে ৬০ টাকা — আপনার একটা ছোট দানও একজন অসহায় মানুষের একবেলার খাবার। "
         + (f"আসছে শুক্রবার আবার {bn_num(served)} জনের থালা সাজানো হবে — আপনিও পাশে থাকুন। " if served else "")
         + f"দান করতে ফোন বা PhonePe করুন {config.PHONE_BN} নম্বরে। "
         "পেজটা ফলো করুন, আর ভিডিওটা ছড়িয়ে দিন। মানুষের পাশে, মানুষের জন্য।")
    return s


def donor_template(names, feed):
    lf = feedmod.last_friday(feed)
    served = (lf or {}).get("served")
    if len(names) == 1:
        s = f"{names[0]}, আপনার দানেই ভরে উঠছে অসহায় মানুষের থালা — অশেষ ধন্যবাদ। আপনারাও এগিয়ে আসুন।"
    elif len(names) <= 6:
        s = (f"{', '.join(names[:-1])} আর {names[-1]} — আপনাদের সবাইকে অশেষ ধন্যবাদ। "
             + (f"আপনাদের জন্যই ভরে উঠেছে {bn_num(served)} মানুষের থালা। " if served else "")
             + "আপনারাও এগিয়ে আসুন।")
    else:
        s = ("এই সপ্তাহে যাঁরা পাশে দাঁড়িয়েছেন, সেই সব দাতাকে অশেষ ধন্যবাদ। "
             + (f"আপনাদের জন্যই ভরে উঠেছে {bn_num(served)} মানুষের থালা। " if served else "")
             + "আপনারাও এগিয়ে আসুন।")
    return s


def template(kind, angle, feed, donor_names, photo_notes=()):
    """AI না পেলে: খাতার সংখ্যা দিয়ে সোজা, সত্যি গল্প।"""
    w = feed.get("week") or {}
    lf = feedmod.last_friday(feed) or {}
    served, menu = lf.get("served"), lf.get("menu")
    lines = ["প্রতি শুক্রবার দুপুরে সিউড়ির বেণীমাধব মোড়ের কাছে একটা ছোট্ট ছাউনির নিচে অপেক্ষা করেন অনেক মানুষ।",
             "তাঁদের অনেকের কাছে এটাই সপ্তাহের সবচেয়ে ভালো খাবার।"]
    if lf.get("date"):
        lines.append(f"গত {bn_date(lf['date'])}, "
                     + (f"{bn_num(served)} জন মানুষ পেট ভরে খেয়েছেন।" if served else "আবার খাবার দেওয়া হয়েছে।"))
    if menu:
        lines.append(f"সেদিনের মেনু ছিল {menu}।")
    lines.append("সাধারণভাবে একটা থালায় ৫০ থেকে ৬০ টাকা খরচ পড়ে। কেউ বাড়তি কিছু খাওয়াতে চাইলে খরচ সেই অনুযায়ী বাড়ে।")
    lines.append("খাবার পুরো নিরামিষ, আর জাত-ধর্ম নির্বিশেষে সবার জন্য।")
    lines.append("প্রতি থালায় নেওয়া হয় মাত্র এক টাকার টোকেন।")
    if w.get("donation_total"):
        lines.append(f"গত সপ্তাহে {bn_num(w.get('donation_count') or '')} জন দাতার কাছ থেকে মোট "
                     f"{bn_num(f'{w['donation_total']:,}')} টাকা দান এসেছে। অনেকে তেল, চাল-ডালের মতো জিনিস দিয়েও পাশে থেকেছেন।")
    lines.append("২০১৯ সাল থেকে এই কাজ চলছে শুধু সাধারণ মানুষের ভালোবাসায়।")
    if kind == "long":
        lines += ["থালা-বাসন, চেয়ার-টেবিল, এমনকি মাথার ওপরের ছাউনিটাও মানুষের দান।",
                  "খাবারের পাশাপাশি পোশাক, চশমা, ওষুধ বিতরণ আর গাছ লাগানোর কাজও হয়।"]
        for p in (feed.get("projects") or [])[:3]:
            lines.append(f"{p.get('name')} — এই কাজ {'চলছে' if p.get('status') != 'শেষ' else 'শেষ হয়েছে'}"
                         + (f", উপকার পেয়েছেন {bn_num(p['beneficiaries'])} জন।" if p.get("beneficiaries") else "।"))
    moods = ["emotional", "emotional", "hopeful", "hopeful", "uplifting"]
    scenes = [{"text": t, "mood": moods[min(i * len(moods) // max(1, len(lines)), 4)]} for i, t in enumerate(lines)]
    # সভাপতির লেখা ছবির বিবরণ — AI না থাকলেও সেই ছবির সময় বিবরণটাই বলা হয়
    for n, p in enumerate(photo_notes):
        note = str(p["note"]).strip().rstrip("।.")
        scenes.insert(min(2 + n, len(scenes)), {"text": f"ছবিতে দেখছেন — {note}।", "mood": "hopeful", "photo": p["key"]})
    out = {"title": ("প্রতি শুক্রবার ২০০ মানুষের মুখে খাবার" if not served else
                     f"গত শুক্রবার {bn_num(served)} জন মানুষ পেট ভরে খেলেন") + " | TIGER ট্রাস্ট, সিউড়ি",
           "thumb_text": "একবেলার খাবার, অনেকটা ভালোবাসা", "description": " ".join(lines[:4]),
           "tags": ["সিউড়ি", "বীরভূম", "দান", "শুক্রবারের খাবার", "Suri", "Birbhum", "charity", "food donation",
                    "TIGER Trust"], "scenes": scenes, "closing": fixed_closing(feed), "writer": "template"}
    if donor_names:
        out["donor_praise"] = donor_template(donor_names, feed)
    return out


def finish(s, kind, angle, feed):
    s["kind"], s["angle"] = kind, angle
    if not s.get("title"):
        s["title"] = "মানুষের পাশে, মানুষের জন্য | TIGER ট্রাস্ট, সিউড়ি"
    footer = (f"\n\n🍛 প্রতি শুক্রবার দুপুরে সিউড়ির বেণীমাধব মোড়ের কাছে অসহায় মানুষদের নিরামিষ খাবার দেওয়া হয় — ২০১৯ থেকে।"
              f"\n🙏 দান করতে: ফোন / PhonePe {config.PHONE}"
              f"\n🌐 ওয়েবসাইট: {config.WEBSITE}"
              f"\n\n{config.CHANNEL_NAME}, সিউড়ি, বীরভূম · {config.MOTTO}"
              "\n(ভিডিওর ছবি ও ভিডিও ট্রাস্টের নিজের তোলা। পর্দার তারিখ = ছবি তোলার তারিখ।)"
              "\n\n#সিউড়ি #বীরভূম #দান #মানবসেবা #TIGERTrust #Suri #Birbhum #charity")
    s["description"] = (s.get("description") or "").strip() + footer
    tags = [t.strip().lstrip("#") for t in s.get("tags") or [] if t.strip()]
    s["tags"] = list(dict.fromkeys(tags + ["TIGER Trust", "সিউড়ি", "দান"]))[:20]
    return s
