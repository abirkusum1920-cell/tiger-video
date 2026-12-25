"""Drive ফোল্ডারের ছবি আর ভিডিও: তালিকা, ডাউনলোড, তোলার তারিখ, কোনটা কবে ব্যবহার হল।

ফোল্ডারটা "Anyone with the link — Viewer"। তালিকা আসে Drive-এর embedded folder view থেকে
(কোনো চাবি লাগে না)। DRIVE_API_KEY থাকলে Drive API দিয়েও চেষ্টা করে।
"""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

import requests
from PIL import Image, ImageOps

from . import config

IST = timezone(timedelta(hours=5, minutes=30))
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
VIDEO_EXT = {".mp4", ".mov", ".3gp", ".mkv", ".webm", ".m4v"}
CATALOG = config.STATE / "media.json"
CACHE = config.WORK / "media"
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}

BN_DIG = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTH = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর",
            "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
BN_DAY = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]


def bn_num(x):
    return str(x).translate(BN_DIG)


def bn_date(ymd, weekday=True):
    """'2026-12-05' → 'শুক্রবার, ৫ ডিসেম্বর ২০২৬'"""
    d = datetime.strptime(ymd, "%Y-%m-%d")
    s = f"{bn_num(d.day)} {BN_MONTH[d.month - 1]} {bn_num(d.year)}"
    return f"{BN_DAY[d.weekday()]}, {s}" if weekday else s


def today_ist():
    return datetime.now(IST).strftime("%Y-%m-%d")


# ---------- তালিকা ----------

def list_folder(folder_id=None):
    """[{id, name, folder: bool}] — ফোল্ডারের সব ফাইল (ভেতরের ফোল্ডারসহ, এক ধাপ)।"""
    folder_id = folder_id or config.DRIVE_FOLDER
    key = os.environ.get("DRIVE_API_KEY", "").strip()
    if key:
        try:
            return _list_api(folder_id, key)
        except Exception as e:
            print(f"  [Drive] API দিয়ে তালিকা হল না ({str(e)[:150]}) — embedded view চেষ্টা")
    return _list_embedded(folder_id)


def _list_api(folder_id, key):
    out, token = [], None
    while True:
        params = {"q": f"'{folder_id}' in parents and trashed=false", "key": key, "pageSize": 1000,
                  "fields": "nextPageToken,files(id,name,mimeType)"}
        if token:
            params["pageToken"] = token
        r = requests.get("https://www.googleapis.com/drive/v3/files", params=params, timeout=60)
        r.raise_for_status()
        j = r.json()
        for f in j.get("files", []):
            out.append({"id": f["id"], "name": f["name"],
                        "folder": f.get("mimeType") == "application/vnd.google-apps.folder"})
        token = j.get("nextPageToken")
        if not token:
            return out


def _list_embedded(folder_id, depth=0):
    last = None
    for attempt in range(3):
        try:
            r = requests.get("https://drive.google.com/embeddedfolderview", params={"id": folder_id},
                             headers=UA, timeout=60)
            if r.status_code == 200 and ("flip-entry" in r.text or "flip-entries" in r.text):
                break
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = e
        time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"Drive ফোল্ডারের তালিকা পাওয়া গেল না ({last}). ফোল্ডারটা কি 'Anyone with the link' আছে?")
    out = []
    for m in re.finditer(r'<div class="flip-entry" id="entry-([\w-]+)"(.*?)<div class="flip-entry-title">(.*?)</div>',
                         r.text, re.S):
        fid, body, name = m.group(1), m.group(2), unescape(m.group(3)).strip()
        is_folder = "/drive/folders/" in body
        out.append({"id": fid, "name": name, "folder": is_folder})
    if depth == 0:  # ভেতরের ফোল্ডারের ফাইলও (এক ধাপ)
        for f in [x for x in out if x["folder"]]:
            try:
                out += [x for x in _list_embedded(f["id"], 1) if not x["folder"]]
            except Exception as e:
                print(f"  [Drive] '{f['name']}' ফোল্ডার পড়া গেল না: {e}")
    return out


def download(fid, dest):
    """পাবলিক ফাইল ডাউনলোড। ঠিকঠাক ফাইল না এলে (HTML পাতা এলে) ভুল ধরে।"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    url = "https://drive.usercontent.google.com/download"
    last = None
    for attempt in range(3):
        try:
            with requests.get(url, params={"id": fid, "export": "download", "confirm": "t"}, headers=UA,
                              stream=True, timeout=120) as r:
                ctype = r.headers.get("content-type", "")
                if r.status_code == 200 and "text/html" not in ctype:
                    tmp = dest.with_suffix(dest.suffix + ".part")
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                    tmp.replace(dest)
                    return dest
                last = f"HTTP {r.status_code} {ctype}"
        except requests.RequestException as e:
            last = e
        time.sleep(4 * (attempt + 1))
    raise RuntimeError(f"ডাউনলোড হল না ({last})")


PART_RE = re.compile(r"^(.+\.\w{2,4})\.part(\d{2,3})of(\d{2,3})$", re.I)


def fetch(it):
    """ফাইল হাতে আনা — টুকরো করা ভিডিও হলে সব টুকরো নামিয়ে জোড়া লাগানো।"""
    dest = local_path(it)
    if not it.get("parts"):
        return download(it["id"], dest)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".joining")
    with open(tmp, "wb") as out:
        for k, pid in enumerate(it["parts"], 1):
            pp = download(pid, CACHE / f"part-{pid}.bin")
            out.write(Path(pp).read_bytes())
            Path(pp).unlink(missing_ok=True)
    tmp.rename(dest)
    return dest


def download_text(fid):
    r = requests.get("https://drive.usercontent.google.com/download",
                     params={"id": fid, "export": "download", "confirm": "t"}, headers=UA, timeout=60)
    r.raise_for_status()
    return r.content.decode("utf-8-sig")


# ---------- তারিখ ----------

def _valid(y, m, d):
    try:
        dt = datetime(int(y), int(m), int(d))
    except ValueError:
        return None
    if dt.year < 2015 or dt > datetime.now() + timedelta(days=2):
        return None
    return dt.strftime("%Y-%m-%d")


def date_from_name(name):
    """ক্যামেরার নাম থেকে তারিখ (IMG_20261120_143026.jpg)। WhatsApp-এর নামে তারিখ পাওয়ার দিন, তোলার নয় — তাই বাদ।"""
    if re.search(r"-WA\d+|WhatsApp", name, re.I):
        return None
    m = re.search(r"(20[12]\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])", name)
    return _valid(*m.groups()) if m else None


def photo_date(path):
    try:
        with Image.open(path) as im:
            ex = im.getexif()
            val = None
            try:
                val = ex.get_ifd(0x8769).get(36867) or ex.get_ifd(0x8769).get(36868)
            except Exception:
                pass
            val = val or ex.get(306)
            if val:
                m = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})", str(val))
                if m:
                    return _valid(*m.groups())
    except Exception:
        pass
    return None


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True)
    try:
        return json.loads(p.stdout or "{}")
    except Exception:
        return {}


def _remux(path):
    """ফোনে ছোট করা ভিডিওতে (MediaRecorder) অনেক সময় দৈর্ঘ্য লেখা থাকে না — নতুন করে মুড়ে ঠিক করা।"""
    path = Path(path)
    tmp = path.with_name(path.stem + ".fix" + (".mkv" if path.suffix.lower() == ".webm" else ".mp4"))
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-fflags", "+genpts", "-i", str(path), "-map", "0:v:0", "-map", "0:a?",
                        "-c", "copy", str(tmp)], capture_output=True)
    if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1000:
        tmp.replace(path)
        return True
    tmp.unlink(missing_ok=True)
    return False


def video_info(path):
    j = probe(path)
    dur = float((j.get("format") or {}).get("duration") or 0)
    if dur <= 0 and _remux(path):
        j = probe(path)
        dur = float((j.get("format") or {}).get("duration") or 0)
    w = h = 0
    rot = 0
    for s in j.get("streams", []):
        if s.get("codec_type") == "video":
            w, h = s.get("width", 0), s.get("height", 0)
            for sd in s.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(sd["rotation"])
            rot = rot or int((s.get("tags") or {}).get("rotate", 0) or 0)
            break
    if abs(rot) in (90, 270):
        w, h = h, w
    date = None
    tags = (j.get("format") or {}).get("tags") or {}
    ct = tags.get("creation_time") or tags.get("com.apple.quicktime.creationdate")
    if ct:
        try:
            dt = datetime.fromisoformat(ct.replace("Z", "+00:00"))
            if dt.tzinfo:
                dt = dt.astimezone(IST)
            if dt.year >= 2015 and dt.year > 1970:
                date = _valid(dt.year, dt.month, dt.day)
        except Exception:
            pass
    return {"dur": round(dur, 2), "w": w, "h": h, "date": date}


# ---------- তালিকার খাতা (catalog) ----------

def load_catalog():
    try:
        return json.loads(CATALOG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_catalog(cat):
    CATALOG.parent.mkdir(exist_ok=True)
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")


def local_path(item):
    ext = Path(item["name"]).suffix.lower() or (".mp4" if item.get("kind") == "video" else ".jpg")
    return CACHE / f"{item['id']}{ext}"


def normalize_photo(src, item):
    """ছবি সোজা করে (EXIF অনুযায়ী ঘুরিয়ে) সাধারণ JPG বানায় — ffmpeg EXIF ঘোরানো বোঝে না।"""
    out = CACHE / f"{item['id']}_n.jpg"
    if out.exists():
        return out
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max(im.size) > 2600:
            im.thumbnail((2600, 2600))
        im.save(out, quality=92)
    return out


def sync(max_new=400):
    """Drive-এর তালিকা মিলিয়ে নতুন ফাইলের তথ্য (তারিখ, মাপ) খাতায় তোলে। ফেরত: catalog।"""
    cat = load_catalog()
    files = list_folder()
    names_seen = {}
    live = set()
    # অ্যাপ থেকে বড় ভিডিও টুকরো করে ওঠে: VID_….mp4.part01of07 — সব টুকরো এলে জোড়া লাগিয়ে একটা ভিডিও
    pieces = {}
    for f in files:
        m = PART_RE.match(f["name"]) if not f["folder"] else None
        if m:
            pieces.setdefault(m.group(1), {})[int(m.group(2))] = (f["id"], int(m.group(3)))
    joined = []
    for base, d in pieces.items():
        n = next(iter(d.values()))[1]
        if set(d) != set(range(1, n + 1)) or any(v[1] != n for v in d.values()):
            print(f"  [Drive] {base}: {len(d)}/{n} টুকরো এসেছে — বাকিগুলো এলে ব্যবহার হবে")
            continue
        joined.append({"id": "parts-" + base, "name": base, "folder": False,
                       "parts": [d[i][0] for i in range(1, n + 1)]})
    for f in [x for x in files if not PART_RE.match(x["name"])] + joined:
        if f["folder"]:
            continue
        ext = Path(f["name"]).suffix.lower()
        kind = "photo" if ext in PHOTO_EXT else "video" if ext in VIDEO_EXT else None
        if not kind:
            continue
        # একই নামের ফাইল দুবার উঠলে একটাই রাখা
        key = f["name"].strip().lower()
        if key in names_seen and names_seen[key] != f["id"]:
            continue
        names_seen[key] = f["id"]
        live.add(f["id"])
        if f["id"] not in cat:
            cat[f["id"]] = {"id": f["id"], "name": f["name"], "kind": kind, "used": [], "new": True}
        if f.get("parts"):
            cat[f["id"]]["parts"] = f["parts"]
    for fid, it in cat.items():
        it["gone"] = fid not in live
    new = [it for it in cat.values() if it.get("new") and not it.get("gone")]
    print(f"  [Drive] মোট {len(live)}টা ছবি/ভিডিও · নতুন {len(new)}টা")
    for i, it in enumerate(new[:max_new]):
        try:
            p = fetch(it)
            if it["kind"] == "photo":
                it["date"] = photo_date(p) or date_from_name(it["name"])
                try:
                    with Image.open(p) as im:
                        im = ImageOps.exif_transpose(im)
                        it["w"], it["h"] = im.size
                except Exception as e:
                    it["bad"] = f"ছবি খোলা গেল না: {str(e)[:80]}"
            else:
                vi = video_info(p)
                it.update({"w": vi["w"], "h": vi["h"], "dur": vi["dur"]})
                it["date"] = vi["date"] or date_from_name(it["name"])
                if vi["dur"] < 1.5 or not vi["w"]:
                    it["bad"] = "ভিডিও খুব ছোট বা পড়া যায় না"
            it.pop("new", None)
            print(f"  [Drive] {i + 1}/{len(new)} {it['name']} · {it['kind']} · তারিখ: {it.get('date') or 'পাওয়া যায়নি'}")
        except Exception as e:
            print(f"  [Drive] {it['name']} পড়া গেল না: {str(e)[:150]}")
    mark_duplicates(cat)
    save_catalog(cat)
    return cat


def _dhash(path, size=16):
    """ছবির 'আঙুলের ছাপ' — একই ছবি আলাদা নামে/আলাদা মাপে উঠলেও মিলে যায়।"""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("L").resize((size + 1, size), Image.LANCZOS)
        px = list(im.getdata())
    bits = 0
    for r in range(size):
        row = px[r * (size + 1):(r + 1) * (size + 1)]
        for c in range(size):
            bits = (bits << 1) | (row[c] > row[c + 1])
    return f"{bits:0{size * size // 4}x}"


def mark_duplicates(cat):
    """ডবল ছবি/ভিডিও খুঁজে 'dup' দাগ দেওয়া — ভিডিওতে একই জিনিস দুবার আসবে না।
    ছবি: আঙুলের ছাপ প্রায় এক হলে; ভিডিও: সময়, মাপ ও তারিখ এক হলে। আগে ওঠা ফাইলটা থাকে।"""
    live = [it for it in cat.values() if not it.get("gone") and not it.get("bad") and not it.get("new")]
    for it in live:
        it.pop("dup", None)
        if it["kind"] == "photo" and not it.get("hash"):
            try:
                it["hash"] = _dhash(local_path(it) if local_path(it).exists() else fetch(it))
            except Exception:
                pass
    keep_ph, keep_vid, n = [], {}, 0
    for it in live:
        if it["kind"] == "photo":
            h = it.get("hash")
            if not h:
                continue
            hv = int(h, 16)
            twin = next((k for k in keep_ph if bin(hv ^ int(k["hash"], 16)).count("1") <= 12), None)
            if twin:
                it["dup"] = twin["name"]
                n += 1
            else:
                keep_ph.append(it)
        else:
            key = (round(it.get("dur", 0), 1), it.get("w"), it.get("h"), it.get("date"))
            if key in keep_vid and it.get("dur"):
                it["dup"] = keep_vid[key]["name"]
                n += 1
            else:
                keep_vid[key] = it
    if n:
        print(f"  [Drive] ডবল পাওয়া গেছে {n}টা — সেগুলো বাদ:",
              ", ".join(f"{it['name']} (= {it['dup']})" for it in live if it.get("dup")))


def capacity(it, shot_sec):
    """একটা ফাইল কটা আলাদা দৃশ্যে ব্যবহার করা যায়।"""
    if it["kind"] == "video":
        return max(1, min(3, int(it.get("dur", 0) // max(4, shot_sec))))
    return 1


def orientation(it):
    """'land' = আড়াআড়ি, 'port' = খাড়া, 'square' = প্রায় চৌকো"""
    w, h = it.get("w") or 0, it.get("h") or 0
    if w > h * 1.05:
        return "land"
    if h > w * 1.05:
        return "port"
    return "square"


def fits(it, orient):
    """বড় ভিডিওতে শুধু আড়াআড়ি, Short-এ শুধু খাড়া (চৌকো দুটোতেই চলে)।"""
    return not orient or orientation(it) in (orient, "square")


VOICE_PREFIX = "VOICE_"   # অ্যাপের "আসল ভয়েস ক্যামেরা"-র ভিডিও — নিজের আওয়াজসহ দেখানো হয়


def is_voice(it):
    return it.get("kind") == "video" and str(it.get("name", "")).upper().startswith(VOICE_PREFIX)


def has_audio(path):
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def voice_items(cat, orient):
    """এখনো ব্যবহার না হওয়া আসল-ভয়েস ভিডিও, নতুনটা আগে। একবার বলা কথা আবার চলে না।"""
    out = [it for it in cat.values() if is_voice(it) and not it.get("used") and not it.get("gone")
           and not it.get("bad") and not it.get("new") and not it.get("dup") and fits(it, orient)]
    return sorted(out, key=lambda it: (it.get("date") or "", it["name"]), reverse=True)


def usable_shots(cat, orient, shot_sec):
    return sum(capacity(it, shot_sec) for it in cat.values()
               if not it.get("gone") and not it.get("bad") and not it.get("new") and not it.get("dup")
               and not is_voice(it) and fits(it, orient))


def pick(cat, shots, shot_sec, prefer_dates=(), seed=0, orient=None):
    """দরকারি সংখ্যক দৃশ্যের জন্য ছবি/ভিডিও বাছাই।
    ফেরত: (fresh_list, old_list) — fresh = গত FRESH_DAYS দিনে ব্যবহার হয়নি।
    প্রতিটা উপাদান: {"item": it, "part": k} (ভিডিওর k-তম অংশ)।"""
    import random
    rnd = random.Random(seed)
    today = datetime.strptime(today_ist(), "%Y-%m-%d")
    pool = [it for it in cat.values() if not it.get("gone") and not it.get("bad") and not it.get("new")
            and not it.get("dup") and not is_voice(it) and fits(it, orient)]

    def last_used(it):
        return max(it.get("used") or ["2000-01-01"])

    def unsaid(it):
        """সভাপতির লেখা বিবরণ আছে কিন্তু এখনো কণ্ঠে বলা হয়নি — এগুলো সবার আগে"""
        return bool(it.get("note")) and it.get("note_said") != it.get("note")

    prefer = set(prefer_dates)

    def fresh(it):
        gap = (today - datetime.strptime(last_used(it), "%Y-%m-%d")).days
        # গল্প যে শুক্রবারের কথা বলছে সেই দিনের ছবি — ২ দিন বিরতি দিলেই আবার চলবে,
        # যাতে কণ্ঠে "১১ ডিসেম্বর" বলার সময় পর্দায় অন্য দিনের তারিখ না আসে
        return unsaid(it) or gap >= config.FRESH_DAYS or (it.get("date") in prefer and gap >= 2)

    def score(it):
        return (0 if unsaid(it) else 1,
                0 if it.get("date") in prefer else 1,
                0 if not it.get("used") else 1,
                last_used(it),
                -(int((it.get("date") or "2000-01-01").replace("-", ""))),
                rnd.random())

    fresh_items = sorted([it for it in pool if fresh(it)], key=score)
    old_items = sorted([it for it in pool if not fresh(it)], key=lambda it: (last_used(it), rnd.random()))

    def expand(items, limit):
        out = []
        for it in items:
            for k in range(capacity(it, shot_sec)):
                out.append({"item": it, "part": k})
                if len(out) >= limit:
                    return out
        return out

    fr = expand(fresh_items, shots)
    old = expand(old_items, max(0, shots - len(fr)) * 2)
    rnd.shuffle(old)
    return fr, old


def mark_note_said(cat, ids):
    """কণ্ঠে বিবরণ বলা হয়ে গেছে — পরের বার আর অগ্রাধিকার নয়"""
    for i in set(ids):
        if i in cat and cat[i].get("note"):
            cat[i]["note_said"] = cat[i]["note"]
    save_catalog(cat)


def mark_used(cat, ids, day=None):
    day = day or today_ist()
    for i in set(ids):
        if i in cat:
            cat[i].setdefault("used", []).append(day)
            cat[i]["used"] = cat[i]["used"][-20:]
    save_catalog(cat)


def prepare(entry):
    """ব্যবহারের আগে ফাইল হাতে আনা। ফেরত: (path, kind)।"""
    it = entry["item"]
    p = fetch(it)
    if it["kind"] == "photo":
        return normalize_photo(p, it), "photo"
    return p, "video"


def cleanup(keep_ids=()):
    if not CACHE.exists():
        return
    for f in CACHE.iterdir():
        if not any(f.name.startswith(k) for k in keep_ids):
            f.unlink(missing_ok=True)
