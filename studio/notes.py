"""ছবি/ভিডিওর বিবরণ — সভাপতি T.I.G.E.R AI অ্যাপের ক্যামেরা তালিকায় ✏️ চেপে লেখেন।
Supabase-এর tiger_media_notes তালিকায় থাকে (ফাইলের নাম → বিবরণ)। ভিডিও তৈরির সময় যে ছবিগুলো
দেখানো হবে, তাদের বিবরণ লেখকের কাছে যায়; সেই ছবি পর্দায় থাকার সময় কণ্ঠে বিবরণের কথা সাজিয়ে বলা হয়।"""
import requests

from . import feed as feedmod

URL = feedmod.SUPA_URL
KEY = feedmod.SUPA_KEY


def _bn(n):
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def load():
    """{ফাইলের নাম (ছোট হাতের): বিবরণ}"""
    try:
        r = requests.get(f"{URL}/rest/v1/tiger_media_notes", params={"select": "name,note"},
                         headers={"apikey": KEY, "Authorization": f"Bearer {KEY}"}, timeout=30)
        r.raise_for_status()
        out = {str(x["name"]).strip().lower(): str(x["note"]).strip() for x in r.json() if str(x.get("note") or "").strip()}
        print(f"  [বিবরণ] {len(out)}টা ছবি/ভিডিওর বিবরণ পাওয়া গেল")
        return out
    except Exception as e:
        print(f"  [বিবরণ] পড়া গেল না ({str(e)[:120]}) — বিবরণ ছাড়াই চলবে")
        return {}


def attach(cat, notes):
    for it in cat.values():
        n = notes.get(str(it.get("name", "")).strip().lower())
        if n:
            it["note"] = n
        else:
            it.pop("note", None)


def choose(entries, kind):
    """যে ছবিগুলো দেখানো হবে তার মধ্যে বিবরণওয়ালাগুলো — [{key, note, date, entry}]"""
    limit = 3 if kind == "short" else 8
    out, seen = [], set()
    for e in entries:
        it = e["item"]
        if it.get("note") and it["id"] not in seen:
            seen.add(it["id"])
            out.append({"key": "ছবি" + _bn(len(out) + 1), "note": it["note"], "date": it.get("date"), "entry": e})
            if len(out) >= limit:
                break
    return out


def prompt_part(photo_notes):
    if not photo_notes:
        return ""
    rows = "\n".join(f'- "{p["key"]}"' + (f" (তোলা {p['date']})" if p.get("date") else "") + f": {p['note']}"
                     for p in photo_notes)
    return f"""
ছবির বিবরণ — ভিডিওতে এই ছবি/ভিডিওগুলোও দেখানো হবে, সভাপতি নিজে প্রতিটার বিবরণ লিখে দিয়েছেন:
{rows}
প্রতিটা বিবরণের জন্য একটা দৃশ্য লিখবে, আর সেই দৃশ্যে "photo": "ছবি১" (যে ছবির কথা) লিখে দেবে — তখন ঠিক সেই ছবিটা পর্দায় থাকবে।
বিবরণের কথা হুবহু পড়বে না: মানে বুঝে সাজিয়ে, অনুভূতি দিয়ে, গল্পের সঙ্গে মিলিয়ে বলবে — কিন্তু মূল কথা আর উদ্দেশ্য একটুও বদলাবে না।
বিবরণে যে কাজটা দেখা যাচ্ছে (যেমন সবজি কাটা, বাজার করা, জলের ট্যাংকি থেকে জল ভরা, রান্নার প্রস্তুতি) সেটা স্পষ্ট শব্দে বলতেই হবে —
শুধু "ব্যস্ত সকাল" বা "প্রস্তুতি"-র মতো ঝাপসা কথা বললে চলবে না। বিবরণে কারও নাম থাকলে সেই নামও বলবে।
বিবরণে নেই এমন কোনো সংখ্যা, নাম, টাকার অঙ্ক বা ঘটনা যোগ করবে না। বাকি সব নিয়ম (খরচ নয়, নিরামিষ ইত্যাদি) মানবে।"""


def facts_part(photo_notes):
    if not photo_notes:
        return ""
    return "\nছবির বিবরণ (সভাপতির লেখা; এগুলো সাজিয়ে, অনুভূতি দিয়ে বলা ঠিক আছে — শুধু নতুন তথ্য যোগ করা চলবে না):\n" + \
        "\n".join(f"- {p['key']}: {p['note']}" for p in photo_notes)


def scene_photo(x, photo_notes):
    """লেখকের দৃশ্য থেকে 'photo' চাবি — ঠিক থাকলে ফেরত দেয়"""
    k = _bn(str((x or {}).get("photo") or "").strip().replace(" ", ""))
    return k if k and any(p["key"] == k for p in photo_notes) else None
