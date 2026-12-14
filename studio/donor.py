"""দাতা সম্মান ভিডিও — অ্যাপে সুইচ চালু থাকলে রোজের ভিডিও শুধু দাতাদের নিয়ে (নাম, দানের অঙ্ক,
রাজি থাকলে ছবি ও দাতার নিজের বলা পরিচয়)।

Short: সাম্প্রতিক ৫ জন পর্যন্ত দাতা। বড় ভিডিও: যিনি পুরো শুক্রবার/প্রকল্পের খরচ দিয়েছেন (না থাকলে সবচেয়ে বড় দাতা)।
একই দাতা বারবার নয় — state/featured.json।
"""
import base64
import json
from datetime import datetime, timedelta

import requests

from . import config, feed as feedmod, gemini, media, notes as notesmod, review
from .media import bn_date, bn_num

FEATURED = "featured.json"


def load_profiles(workdir):
    """রাজি হওয়া দাতাদের ছবি ও পরিচয় (Supabase)। ফেরত: {donor_id: {name, details, photo_path}}"""
    try:
        r = requests.get(f"{feedmod.SUPA_URL}/rest/v1/tiger_donor_profiles", timeout=60,
                         params={"select": "id,name,details,photo,consent"},
                         headers={"apikey": feedmod.SUPA_KEY, "Authorization": f"Bearer {feedmod.SUPA_KEY}"})
        r.raise_for_status()
        rows = r.json()
    except Exception as e:
        print(f"  [দাতা] ছবি ও পরিচয় আনা গেল না: {str(e)[:150]}")
        return {}
    out = {}
    for row in rows:
        if not row.get("consent"):
            continue
        p = None
        if row.get("photo"):
            try:
                p = workdir / f"donor_{row['id']}.jpg"
                p.write_bytes(base64.b64decode(row["photo"]))
            except Exception:
                p = None
        out[row["id"]] = {"name": row.get("name", ""), "details": (row.get("details") or "").strip(), "photo": p}
    print(f"  [দাতা] ছবি/পরিচয় আছে: {len(out)} জনের")
    return out


def _load_state():
    try:
        return json.loads((config.STATE / FEATURED).read_text(encoding="utf-8"))
    except Exception:
        return {}


def mark_featured(ids):
    st = _load_state()
    for i in ids:
        st[i] = media.today_ist()
    (config.STATE / FEATURED).write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _days_since(day):
    try:
        return (datetime.strptime(media.today_ist(), "%Y-%m-%d") - datetime.strptime(day, "%Y-%m-%d")).days
    except Exception:
        return 9999


def aggregate(dons, days=30):
    since = (datetime.strptime(media.today_ist(), "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    g = {}
    for d in dons:
        if not d.get("donor_id") or d.get("date", "") < since:
            continue
        x = g.setdefault(d["donor_id"], {"id": d["donor_id"], "name": d.get("name", ""), "total": 0, "items": [],
                                         "full": False, "last": ""})
        x["total"] += int(d.get("amount") or 0)
        x["items"].append({"date": d.get("date"), "amount": int(d.get("amount") or 0), "purpose": d.get("purpose", ""),
                           "full_sponsor": bool(d.get("full_sponsor"))})
        x["full"] = x["full"] or bool(d.get("full_sponsor"))
        if d.get("date", "") > x["last"]:
            x["last"], x["name"] = d["date"], d.get("name", x["name"])
    return list(g.values())


# খাতার নামের বদলে ভিডিওতে যে পুরো নাম বলা/দেখানো হবে (দাতার পরিবার বা সভাপতির কথামতো)
DISPLAY_NAMES = {"গোপা গড়াই": "গোপা গড়াই মন্ডল"}


def choose(kind, data, profiles):
    """ফেরত: দাতাদের তালিকা (Short-এ ৫ পর্যন্ত, বড়-তে ১ জন) — না পেলে []।"""
    dons = [dict(d, name=DISPLAY_NAMES.get(str(d.get("name", "")).strip(), d.get("name", "")))
            for d in (data.get("donations") or [])]
    st = _load_state()
    if kind == "short":
        pool = [x for x in aggregate(dons, 30) if _days_since(st.get(x["id"], "2000-01-01")) >= 30]
        pool.sort(key=lambda x: (x["id"] not in profiles or not profiles[x["id"]].get("photo"), -x["total"], x["last"]))
        return pool[:5]
    pool = [x for x in aggregate(dons, 45) if _days_since(st.get(x["id"], "2000-01-01")) >= 60]
    full = sorted([x for x in pool if x["full"]], key=lambda x: x["last"], reverse=True)
    if full:
        return full[:1]
    pool = [x for x in aggregate(dons, 30) if _days_since(st.get(x["id"], "2000-01-01")) >= 30]
    pool.sort(key=lambda x: (-max(i["amount"] for i in x["items"]), x["last"]))
    return pool[:1]


def following_fridays(data, donor):
    """দানের পরের শুক্রবার(গুলো)র আসল তথ্য (কতজন, মেনু)।"""
    out = []
    for it in donor["items"]:
        d = datetime.strptime(it["date"], "%Y-%m-%d")
        fri = (d + timedelta(days=(4 - d.weekday()) % 7)).strftime("%Y-%m-%d")
        f = next((x for x in data.get("fridays") or [] if x.get("date") == fri), None)
        if f and f not in out:
            out.append(f)
    return out


def taka(n):
    return f"{bn_num(f'{int(n):,}')} টাকা"


def _donor_facts(d, profiles):
    p = profiles.get(d["id"]) or {}
    return {"নাম": d["name"], "এই সময়ে মোট দান": taka(d["total"]),
            "দানগুলো": [{"তারিখ": bn_date(i["date"]), "টাকা": taka(i["amount"]), "কীসের জন্য": i["purpose"],
                         "পুরো শুক্রবার/প্রকল্পের খরচ": "হ্যাঁ" if i["full_sponsor"] else "না"} for i in d["items"]],
            "দাতার নিজের সম্মতিতে দেওয়া পরিচয়": p.get("details") or "দেওয়া হয়নি — নাম আর দান ছাড়া কিছু বলবে না"}


RULES = """নিয়ম:
১. সহজ, আন্তরিক পশ্চিমবঙ্গের বাংলা। গভীর কৃতজ্ঞতা আর সম্মান — কিন্তু বাড়াবাড়ি বা মিথ্যে প্রশংসা নয়।
২. দাতার নাম, দানের অঙ্ক, তারিখ, উদ্দেশ্য আর 'পরিচয়' — ঠিক যেমন দেওয়া আছে। পরিচয়ে যা লেখা নেই (বয়স, পেশা, পরিবার, জীবনের ঘটনা) তা কখনো বানাবে না, আন্দাজও করবে না।
৩. দানের অঙ্ক বলা যাবে (বাংলা অঙ্কে, যেমন ৫,০০০ টাকা)।
৪. খাবার সবসময় নিরামিষ — মাছ-মাংস-ডিমের কথা নয়। মেনু ঠিক যেমন লেখা।
৫. ট্রাস্টের খরচের মোট অঙ্ক, ঘাটতি বা ব্যালান্স বলবে না। থালাপিছু খরচ বলতে হলে: সাধারণভাবে ৫০ থেকে ৬০ টাকা।
৬. আয়করে ছাড় (৮০জি) পাওয়া যায় — এমন কথা বলবে না।
৭. ফোন নম্বর লিখবে: ৯৮৩২৮ ৯৯৩০৯। কোনো ইমোজি, # বা * নয়। ছোট ছোট বাক্য — কণ্ঠে পড়া হবে।
৮. নামের সঙ্গে মহাশয়/মহাশয়া, শ্রী/শ্রীমতী বা অন্য কোনো সম্বোধন যোগ করবে না — নাম দেখে কে পুরুষ কে মহিলা আন্দাজ করবে না।
৯. দাতার নাম সবসময় ঠিক 'নাম' ঘরে যেমন লেখা, পুরোটা — পরিচয়ের লেখায় নাম অন্যভাবে (ছোট করে বা অন্য পদবিতে) থাকলেও 'নাম' ঘরেরটাই বলবে।
১০. পরিচয়ের লেখায় বানান ভুল থাকলে ঠিক বানানে বলবে, কিন্তু অর্থ একটুও বদলাবে না।
১১. যাঁরা খেয়েছেন বা দাতার পরিবার — তাঁদের মনের ভাব, কান্না, হাসি, আশীর্বাদ বা কৃতজ্ঞতার কথা পরিচয়ে না থাকলে বানাবে না।
১২. "ঐতিহাসিক", "অভূতপূর্ব", "অঝোর ধারায়" ধরনের বাড়াবাড়ি শব্দ নয়। প্রতিটা শব্দের বানান ঠিক হবে — অর্থহীন বা ভুল শব্দ নয়।"""


def write(kind, donors, data, profiles, photo_notes=()):
    photo_notes = list(photo_notes)
    trust = "\n".join("- " + x for x in config.TRUST_FACTS)
    if kind == "short":
        facts = [_donor_facts(d, profiles) for d in donors]
        prompt = f"""T.I.G.E.R The Charitable Trust (সিউড়ি, বীরভূম)-এর "দাতা সম্মান" Short (৪০–৭০ সেকেন্ড)-এর কণ্ঠের স্ক্রিপ্ট লেখো।
পর্দায় একে একে প্রতিটা দাতার নাম, দানের অঙ্ক আর (থাকলে) ছবি দেখানো হবে।

{RULES}

{review.lessons_text()}

ট্রাস্টের তথ্য:
{trust}

দাতারা (এই ক্রমে):
{json.dumps(facts, ensure_ascii=False, indent=1)}

শুধু একটা JSON দাও:
{{"title": শিরোনাম (৫০–৯০ অক্ষর, শেষে ' | TIGER ট্রাস্ট, সিউড়ি'), "thumb_text": থাম্বনেইলের ৩–৬ শব্দ,
"description": ৩–৫ লাইনের বর্ণনা (দাতাদের নাম আর ধন্যবাদ), "tags": ১০–১৫টা ট্যাগ,
"intro": শুরুর ১টা বাক্য (১৫ শব্দের মধ্যে, মন ছুঁয়ে যাওয়া),
"donors": প্রতিটা দাতার জন্য একটা করে লেখা ({len(donors)}টা, একই ক্রমে; প্রতিটা ২০ শব্দের মধ্যে: নাম, দানের অঙ্ক, কীসের জন্য, পরিচয় থাকলে সেটুকু, ছোট্ট ধন্যবাদ),
"closing": শেষের কথা (৪৫ শব্দের মধ্যে): থালাপিছু ৫০–৬০ টাকার কথা, আপনিও এই তালিকায় নাম লেখান — দানের অনুরোধ, ফোন/PhonePe ৯৮৩২৮ ৯৯৩০৯, পেজ ফলো করার অনুরোধ, শেষ বাক্য "মানুষের পাশে, মানুষের জন্য।"}}"""
    else:
        d = donors[0]
        fr = following_fridays(data, d)
        prompt = f"""T.I.G.E.R The Charitable Trust (সিউড়ি, বীরভূম)-এর "দাতা সম্মান" বড় ভিডিও (৫–১০ মিনিট)-এর কণ্ঠের স্ক্রিপ্ট লেখো —
পুরো ভিডিও একজন দাতাকে নিয়ে, তাঁকে সম্মান জানাতে। পর্দায় তাঁর নাম বড় করে, দানের অঙ্ক আর (থাকলে) ছবি দেখানো হবে,
বাকি সময় ট্রাস্টের নিজের তোলা ছবি/ভিডিও (তাঁর দানের দিনের আশেপাশের)।

{RULES}

{review.lessons_text()}

ট্রাস্টের তথ্য:
{trust}

দাতা:
{json.dumps(_donor_facts(d, profiles), ensure_ascii=False, indent=1)}

তাঁর দানের পরের শুক্রবারের আসল তথ্য (থাকলে):
{json.dumps(fr, ensure_ascii=False)}

{notesmod.prompt_part(photo_notes)}

গল্পের ধাপ: শুরুতে মন ছোঁয়া প্রশ্ন বা দৃশ্য → দাতার পরিচয় আর দান → সেই দান কী করল (পরের শুক্রবার কতজন খেলেন, কী রান্না হল — শুধু উপরের তথ্য থেকে) →
ট্রাস্টের কাজ (২০১৯ থেকে প্রতি শুক্রবার, নিরামিষ, জাত-ধর্ম নির্বিশেষে, ১ টাকার টোকেন) → দাতার প্রতি কৃতজ্ঞতা আর তাঁকে উৎসাহ → সাধারণ মানুষের প্রতি আহ্বান।

শুধু একটা JSON দাও:
{{"title": শিরোনাম (৫০–৯০ অক্ষর, দাতার নামসহ, শেষে ' | TIGER ট্রাস্ট, সিউড়ি'), "thumb_text": থাম্বনেইলের ৩–৬ শব্দ, "description": ৩–৬ লাইন, "tags": ১০–১৫টা,
"scenes": ৩০–৪৪টা দৃশ্য, প্রতিটা {{"text": ২–৩ বাক্য, "mood": "emotional" বা "hopeful" বা "uplifting", "show": "donor" বা "footage"}} —
   "donor" মানে সেই দৃশ্যে দাতার নাম/ছবির পর্দা (৪–৬টা দৃশ্যে, যেখানে তাঁর কথা বলা হচ্ছে); বাকি "footage"। মোট ৬৫০–৯৫০ শব্দ।
"closing": শেষের ৩–৪ বাক্য: থালাপিছু ৫০–৬০ টাকা, আপনিও এভাবে একটা শুক্রবারের খাবার দিতে পারেন — দানের অনুরোধ, ফোন/PhonePe ৯৮৩২৮ ৯৯৩০৯,
   ফলো করার অনুরোধ, শেষ বাক্য "মানুষের পাশে, মানুষের জন্য।"}}"""
    if kind == "short":
        facts_text = json.dumps(facts, ensure_ascii=False, indent=1)
    else:
        facts_text = (json.dumps(_donor_facts(d, profiles), ensure_ascii=False, indent=1)
                      + "\nদানের পরের শুক্রবার: " + json.dumps(fr, ensure_ascii=False) + notesmod.facts_part(photo_notes))
    try:
        text, _ = gemini.generate(prompt, json_mode=True, temperature=0.8, rounds=4)
        s = gemini.parse_json(text)
        if kind == "short":
            texts = [str(t).strip() for t in s.get("donors") or []]
            if len(texts) != len(donors) or not all(texts):
                raise ValueError("দাতার সংখ্যার সঙ্গে লেখা মিলছে না")
            scenes = [{"text": str(s.get("intro") or "").strip(), "mood": "emotional"}] if s.get("intro") else []
            scenes += [{"text": t, "mood": "uplifting", "donor": i} for i, t in enumerate(texts)]
        else:
            scenes = [{"text": str(x.get("text", "")).strip(), "mood": x.get("mood", "hopeful"),
                       **({"donor": 0} if x.get("show") == "donor" else {}),
                       **({"photo": notesmod.scene_photo(x, photo_notes)}
                          if x.get("show") != "donor" and notesmod.scene_photo(x, photo_notes) else {})}
                      for x in s.get("scenes") or [] if isinstance(x, dict) and str(x.get("text", "")).strip()]
            if len(scenes) < 20:
                raise ValueError(f"দৃশ্য কম ({len(scenes)})")
            if not any("donor" in x for x in scenes[:2]):
                scenes[0]["donor"] = 0
        closing = str(s.get("closing") or "").strip()
        out = {"title": str(s.get("title") or "").strip(), "thumb_text": str(s.get("thumb_text") or "").strip(),
               "description": str(s.get("description") or "").strip(), "tags": [str(t) for t in s.get("tags") or []],
               "scenes": scenes, "closing": closing, "writer": "gemini"}
        out = review.check(out, facts_text, kind)
    except Exception as e:
        print(f"  [দাতা-গল্প] AI দিয়ে হল না ({str(e)[:150]}) — সহজ গল্প")
        out = template(kind, donors, data, profiles)
    from . import writer
    if "৯৮৩২৮" not in out["closing"]:
        out["closing"] = writer.fixed_closing(data)
    if "৫০" not in out["closing"]:
        out["closing"] = writer.PLATE_LINE + " " + out["closing"]
    out = writer.finish(out, kind, "donor", data)
    return out


def template(kind, donors, data, profiles):
    def line(d):
        p = profiles.get(d["id"]) or {}
        last = d["items"][0]
        s = f"{d['name']} — {taka(d['total'])} দান করেছেন{' (' + last['purpose'] + ')' if last.get('purpose') else ''}।"
        if p.get("details"):
            s += f" {p['details']}।"
        return s + " আপনার বড় হৃদয়কে আমাদের প্রণাম।"
    if kind == "short":
        scenes = [{"text": "যাঁদের ভালোবাসায় প্রতি শুক্রবার সিউড়িতে অসহায় মানুষের থালা ভরে ওঠে, আজ তাঁদের কথা।", "mood": "emotional"}]
        scenes += [{"text": line(d), "mood": "uplifting", "donor": i} for i, d in enumerate(donors)]
    else:
        d = donors[0]
        scenes = [{"text": line(d), "mood": "emotional", "donor": 0}]
        for f in following_fridays(data, d):
            scenes.append({"text": f"তাঁর দানের পরের শুক্রবার, {bn_date(f['date'])}, "
                                   + (f"{bn_num(f['served'])} জন মানুষ পেট ভরে খেয়েছেন।" if f.get("served") else "খাবার দেওয়া হয়েছে।"),
                           "mood": "hopeful"})
        for t in config.TRUST_FACTS[1:8]:
            scenes.append({"text": t, "mood": "hopeful"})
        scenes.append({"text": f"{d['name']}, আপনার এই দান কত মানুষের মুখে হাসি ফুটিয়েছে। আমাদের আন্তরিক কৃতজ্ঞতা।",
                       "mood": "uplifting", "donor": 0})
    names = ", ".join(d["name"] for d in donors)
    return {"title": (f"{donors[0]['name']}-কে আন্তরিক কৃতজ্ঞতা" if kind == "long" else "যাঁদের ভালোবাসায় ভরে ওঠে থালা")
            + " | TIGER ট্রাস্ট, সিউড়ি", "thumb_text": "দাতাদের প্রণাম", "description": f"আন্তরিক ধন্যবাদ: {names}।",
            "tags": ["দাতা", "কৃতজ্ঞতা", "সিউড়ি", "বীরভূম", "দান", "charity", "Suri"], "scenes": scenes,
            "closing": "", "writer": "template"}
