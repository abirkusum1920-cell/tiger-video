"""বাস্তব বাদ্যযন্ত্রের মিউজিক — Kevin MacLeod (incompetech.com), Creative Commons BY 4.0।
প্রতিটা ট্র্যাক মেজাজ অনুযায়ী ভাগ করা। ব্যবহার করলে বর্ণনায় কৃতজ্ঞতা দিতে হয় (সিস্টেম নিজেই দেয়)।"""
import os
import random
import urllib.parse
from pathlib import Path

import requests

BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
CACHE = Path(os.environ.get("MUSIC_CACHE", Path.home() / ".cache" / "tiger-music"))
LICENSE = ("Licensed under Creative Commons: By Attribution 4.0 License "
           "http://creativecommons.org/licenses/by/4.0/")

MOODS = {
    # আবেগ / মন ছোঁয়া
    "emotional": ["Heartwarming", "Wholesome", "Healing", "Dreams Become Real", "Inspired", "Dream Culture"],
    # আশা / আলো
    "hopeful": ["Bathed in the Light", "Floating Cities", "Fearless First", "Easy Lemon", "Lightless Dawn"],
    # চনমনে / জমজমাট (ধন্যবাদ, ডাক)
    "uplifting": ["Carefree", "Life of Riley", "Exhilarate", "Movement Proposition", "Heroic Age", "Wallpaper"],
}
ALIASES = {"sad": "emotional", "calm": "emotional", "touching": "emotional", "warm": "emotional",
           "wonder": "hopeful", "inspiring": "hopeful", "ending": "hopeful", "hope": "hopeful",
           "fun": "uplifting", "happy": "uplifting", "epic": "uplifting", "energetic": "uplifting",
           "lively": "uplifting", "thanks": "uplifting"}


def norm_mood(m):
    m = (m or "").strip().lower()
    return m if m in MOODS else ALIASES.get(m, "hopeful")


def fetch(name):
    """ট্র্যাক ডাউনলোড (একবার নামালে ক্যাশে থাকে)। না পেলে None।"""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (name.replace("/", "_") + ".mp3")
    if path.exists() and path.stat().st_size > 200_000:
        return path
    url = BASE + urllib.parse.quote(name) + ".mp3"
    try:
        r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0 (tiger-video-studio)"})
        if r.status_code == 200 and len(r.content) > 200_000 and r.content[:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3"):
            path.write_bytes(r.content)
            return path
        print(f"  [মিউজিক] '{name}' পাওয়া গেল না (HTTP {r.status_code})")
    except Exception as e:
        print(f"  [মিউজিক] '{name}' ডাউনলোড ব্যর্থ: {e}")
    return None


def pick(mood, avoid=()):
    names = [n for n in MOODS[norm_mood(mood)] if n not in avoid]
    random.shuffle(names)
    for n in names:
        p = fetch(n)
        if p:
            return n, p
    return None, None


def _dur(p):
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def segments(moods, durs, max_segments):
    """পরপর একই মেজাজের দৃশ্য জুড়ে মিউজিকের ভাগ; খুব বেশি ভাগ হলে ছোটগুলো পাশের সঙ্গে মেশায়।"""
    segs = []
    for m, d in zip(moods, durs):
        m = norm_mood(m)
        if segs and segs[-1][0] == m:
            segs[-1][1] += d
        else:
            segs.append([m, d])
    while len(segs) > max_segments:
        i = min(range(len(segs)), key=lambda k: segs[k][1])
        j = i - 1 if i > 0 and (i == len(segs) - 1 or segs[i - 1][1] >= segs[i + 1][1]) else i + 1
        segs[j][1] += segs[i][1]
        del segs[i]
        merged = []
        for m, d in segs:  # পাশাপাশি একই মেজাজ জোড়া
            if merged and merged[-1][0] == m:
                merged[-1][1] += d
            else:
                merged.append([m, d])
        segs = merged
    return segs


def build(moods, durs, out_path, max_segments, xf=1.5, recent=()):
    """দৃশ্যের মেজাজ অনুযায়ী বাস্তব মিউজিক জুড়ে একটা ট্র্যাক। ফেরত: (path, ব্যবহৃত ট্র্যাকের নাম) বা (None, [])।"""
    import subprocess
    segs = segments(moods, durs, max_segments)
    used, inputs, n = [], [], 0
    for i, (mood, d) in enumerate(segs):
        # গত কয়েকটা ভিডিওর বাজনা বাদ; সব বাদ পড়লে শুধু এই ভিডিওতে যা বাজছে সেটুকু বাদ
        name, p = pick(mood, avoid=list(used) + list(recent))
        if not p:
            name, p = pick(mood, avoid=used)
        if not p:
            return None, []
        used.append(name)
        # ক্রসফেড ঠিক দৃশ্য বদলের মুহূর্তকে মাঝখানে রেখে
        need = d + (xf / 2 if i > 0 else 0) + (xf / 2 if i < len(segs) - 1 else 0) + (2.5 if i == len(segs) - 1 else 0)
        total = _dur(p)
        # এপিক/মজার ট্র্যাকে সরাসরি জমজমাট অংশ থেকে শুরু; বাকিগুলো শুরু থেকে
        off = 0.0
        if norm_mood(mood) == "uplifting" and total > need + 25:
            off = random.uniform(6, min(30, total - need - 1))
        loop = ["-stream_loop", "-1"] if total < need + off else []
        inputs += loop + ["-ss", f"{off:.2f}", "-t", f"{need:.2f}", "-i", str(p)]
        n += 1
        print(f"  [মিউজিক] অংশ {i + 1}: {mood} — \"{name}\" ({d:.1f} সে.)")
    chain, last = "", "0:a"
    for k in range(1, n):
        chain += f"[{last}][{k}:a]acrossfade=d={xf}:c1=tri:c2=tri[x{k}];"
        last = f"x{k}"
    total_len = sum(d for _, d in segs) + 2.5
    chain += (f"[{last}]loudnorm=I=-16:TP=-2:LRA=11,afade=t=in:d=0.4,"
              f"afade=t=out:st={max(0.5, total_len - 2.0):.2f}:d=2.0[m]")
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", chain, "-map", "[m]",
                        "-ar", "44100", "-ac", "2", str(out_path)], capture_output=True, text=True)
    if p.returncode != 0:
        print(f"  [মিউজিক] জোড়া লাগানো ব্যর্থ: {p.stderr[-400:]}")
        return None, []
    return out_path, used


def credit_line(names):
    names = sorted(set(n for n in names if n))
    if not names:
        return ""
    return ("🎵 মিউজিক: " + ", ".join(f'"{n}"' for n in names)
            + " — Kevin MacLeod (incompetech.com). " + LICENSE)


if __name__ == "__main__":  # সব ট্র্যাক যাচাই
    ok = 0
    for mood, names in MOODS.items():
        for n in names:
            p = fetch(n)
            print(("✓" if p else "✗"), mood, n)
            ok += bool(p)
    print(f"মোট পাওয়া গেছে: {ok}")
