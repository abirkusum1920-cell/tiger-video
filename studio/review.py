"""স্ক্রিপ্ট পরীক্ষা — কণ্ঠ তৈরির আগে শেষবার দেখে নেওয়া।

১. ভুলের খাতা (state/lessons.json): আগে যে ভুল হয়েছে, তা প্রতিটা লেখার নির্দেশে যায়
   আর জানা ভুল শব্দ নিজে থেকেই ঠিক করা হয় (যেমন "ছবিনে" → "ছবিতে")।
২. বানান পরীক্ষা: ভুল বানান বা অর্থহীন শব্দ ঠিক করা।
৩. সত্যি পরীক্ষা: দেওয়া তথ্যে নেই এমন কথা (বানানো ঘটনা, মানুষের মনের ভাব, আশীর্বাদ, কান্না,
   বাড়াবাড়ি বিশেষণ) সরিয়ে দেওয়া বা ঠিক করা।
AI-পরীক্ষা ব্যর্থ হলেও ভিডিও আটকাবে না — শুধু জানা ভুলগুলো ঠিক করে এগোবে।
"""
import json
import re
from pathlib import Path

from . import config, gemini

LESSONS = Path(__file__).resolve().parent.parent / "state" / "lessons.json"


def lessons():
    try:
        return json.loads(LESSONS.read_text(encoding="utf-8"))
    except Exception:
        return []


def lessons_text():
    """লেখার নির্দেশে যোগ করার জন্য — আগের ভুলগুলো।"""
    ls = lessons()
    if not ls:
        return ""
    rows = []
    for x in ls:
        line = f"- {x.get('rule', '')}"
        if x.get("wrong"):
            line += f" (ভুল হয়েছিল: \"{x['wrong']}\"" + (f" → ঠিক: \"{x['right']}\"" if x.get("right") else "") + ")"
        rows.append(line)
    return "আগের ভিডিওতে যে ভুলগুলো হয়েছিল — এগুলো আর কখনো করবে না:\n" + "\n".join(rows)


def _word_fixes(text):
    for x in lessons():
        w, r = x.get("wrong"), x.get("right")
        if w and r and x.get("type") == "spelling":
            text = re.sub(rf"(?<![ঀ-৿]){re.escape(w)}(?![ঀ-৿])", r, text)
    return text


def _lines(out):
    """(চাবি, লেখা) — যে লেখাগুলো কণ্ঠে পড়া হবে"""
    items = [(("scene", i), s["text"]) for i, s in enumerate(out.get("scenes", []))]
    if out.get("donor_praise"):
        items.append((("praise", 0), out["donor_praise"]))
    if out.get("closing"):
        items.append((("closing", 0), out["closing"]))
    return items


def _set(out, key, text):
    kind, i = key
    if kind == "scene":
        out["scenes"][i]["text"] = text
    elif kind == "praise":
        out["donor_praise"] = text
    else:
        out["closing"] = text


_TOTAL_RE = re.compile(r"(মোট|সপ্তাহের|এই সপ্তাহে).{0,40}(দান|অনুদান|জমা)")


def _drop_totals(t):
    """দানের মোট অঙ্ক বা মোট দানের সংখ্যা কণ্ঠে যাবে না — ওই বাক্যটা বাদ।"""
    parts = re.split(r"(?<=।)", t)
    kept = [p for p in parts if not (_TOTAL_RE.search(p) and re.search(r"[0-9০-৯]", p))]
    return "".join(kept).strip() if len(kept) != len(parts) else t


def check(out, facts, kind):
    """out = লেখক যা লিখেছে; facts = যে তথ্য দিয়ে লেখা হয়েছে (লেখা)। ফেরত: ঠিক করা out।"""
    # ১. জানা ভুল শব্দ
    for key, t in _lines(out):
        nt = _drop_totals(_word_fixes(t))
        if nt != t:
            _set(out, key, nt)
    for k in ("title", "description", "thumb_text"):
        if out.get(k):
            out[k] = _word_fixes(out[k])
    if out.get("writer") != "gemini":
        return out

    # ২ ও ৩. AI দিয়ে বানান ও সত্যি পরীক্ষা
    items = _lines(out)
    numbered = "\n".join(f"{n}. {t}" for n, (_, t) in enumerate(items))
    prompt = f"""তুমি একজন কড়া বাংলা সম্পাদক আর তথ্য-পরীক্ষক। T.I.G.E.R The Charitable Trust (সিউড়ি)-এর একটা
{'Short' if kind == 'short' else 'বড়'} ভিডিওর কণ্ঠের লাইনগুলো নিচে দেওয়া আছে। এগুলো কণ্ঠে পড়া হবে।

প্রতিটা লাইন পড়ে দেখো:
ক. বানান ভুল, টাইপের ভুল বা অর্থহীন শব্দ আছে কি না (যেমন "ছবিনে" — হওয়া উচিত "ছবিতে")। থাকলে ঠিক করো।
খ. নিচের 'তথ্য'-তে নেই এমন কোনো ঘটনা, সংখ্যা, নাম, উক্তি বা দাবি আছে কি না। বিশেষ করে:
   - যাঁরা খেয়েছেন বা যাঁরা দান করেছেন তাঁদের মনের ভাব, কান্না, হাসি, আশীর্বাদ, কৃতজ্ঞতা জানানো — তথ্যে না থাকলে বানানো।
   - "ঐতিহাসিক", "অভূতপূর্ব", "বিরল", "অঝোর ধারায়" ধরনের বাড়াবাড়ি বিশেষণ।
   - তথ্যে নেই এমন কাজের বর্ণনা (কে কী করলেন, কোথায় দাঁড়ালেন)।
   তবে 'তথ্য'-এ সভাপতির লেখা "ছবির বিবরণ" থাকলে, সেই বিবরণের কথা সাজিয়ে, অনুভূতি দিয়ে বলা ভুল নয় — যতক্ষণ মূল কথা ঠিক আছে
   আর নতুন সংখ্যা/নাম/ঘটনা যোগ হয়নি, সেটা বদলাবে না।
   এমন অংশ থাকলে শুধু সেই অংশ বাদ দিয়ে বা তথ্য অনুযায়ী লিখে লাইনটা ঠিক করো। পুরো লাইনটাই বানানো হলে "remove" করো।
গ. ট্রাস্টের খরচের মোট অঙ্ক, ঘাটতি, ব্যালান্স বা আয়করে ছাড়ের কথা থাকলে সরাও। মাছ-মাংস-ডিমের কথা থাকলে সরাও।
ঘ. 'তথ্য'-এর লেখাতেও বানান ভুল থাকতে পারে (যেমন "ইন্দরা পল্লী" আসলে "ইন্দিরা পল্লী")। লাইনে ঠিক বানান থাকলে
   তথ্যের ভুল বানানে কখনো বদলাবে না — শুধু অর্থ বা ঘটনা না মিললে বদলাবে।
ঙ. যা ঠিক আছে তা একটুও বদলাবে না। লেখার ধরন, আবেগ আর দৈর্ঘ্য যতটা সম্ভব একই রাখবে।
   ফোন নম্বর "৯৮৩২৮ ৯৯৩০৯" আর "৫০ থেকে ৬০ টাকা"-র কথা যেখানে আছে, সেখানে থাকবেই।

{lessons_text()}

তথ্য (এর বাইরে কিছু সত্যি বলে ধরবে না):
{facts}

ট্রাস্টের তথ্য:
{chr(10).join('- ' + x for x in config.TRUST_FACTS)}

লাইনগুলো:
{numbered}

শুধু একটা JSON দাও:
{{"fix": [{{"n": লাইনের নম্বর, "text": ঠিক করা পুরো লাইন, "why": কী ভুল ছিল (ছোট করে)}}],
 "remove": [{{"n": লাইনের নম্বর, "why": কেন}}]}}
কোনো ভুল না থাকলে দুটোই খালি তালিকা।"""
    try:
        text, _ = gemini.generate(prompt, json_mode=True, temperature=0.2)
        res = gemini.parse_json(text)
    except Exception as e:
        print(f"  [পরীক্ষা] AI-পরীক্ষা হল না ({str(e)[:150]}) — শুধু জানা ভুলগুলো ঠিক করা হল")
        return out
    log = []
    for f in res.get("fix") or []:
        try:
            n, nt = int(f["n"]), str(f["text"]).strip()
        except Exception:
            continue
        if not (0 <= n < len(items)) or not nt or nt == items[n][1]:
            continue
        key, old = items[n]
        # দরকারি কথা হারিয়ে গেলে সেই ঠিক-করা বাদ
        if ("৯৮৩২৮" in old and "৯৮৩২৮" not in nt) or ("৫০" in old and "৫০" not in nt):
            continue
        if len(nt) < len(old) * 0.35:
            continue
        _set(out, key, nt)
        log.append(f"ঠিক করা ({f.get('why', '')}): {old}  →  {nt}")
    drop = set()
    for f in res.get("remove") or []:
        try:
            n = int(f["n"])
        except Exception:
            continue
        if 0 <= n < len(items) and items[n][0][0] == "scene":
            sc = out["scenes"][items[n][0][1]]
            if "donor" in sc or "photo" in sc or "৯৮৩২৮" in sc["text"]:
                continue  # দাতার পর্দা বা ফোন নম্বরের দৃশ্য সরানো হবে না
            drop.add(items[n][0][1])
            log.append(f"বাদ ({f.get('why', '')}): {sc['text']}")
    if drop and len(out["scenes"]) - len(drop) >= 4:
        out["scenes"] = [s for i, s in enumerate(out["scenes"]) if i not in drop]
    out["review"] = log
    print(f"  [পরীক্ষা] বানান ও সত্যি পরীক্ষা: {len(log)}টা বদল" + ("".join("\n    - " + x for x in log)))
    return out
