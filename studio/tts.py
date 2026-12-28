"""বাংলা কণ্ঠ।
প্রথম পছন্দ: Gemini-TTS (মানুষের মতো স্বাভাবিক, ঢং নির্দেশ দেওয়া যায়) — একই Gemini চাবিতে চলে।
বিকল্প: Microsoft Edge নিউরাল কণ্ঠ (edge-tts)।"""
import asyncio
import base64
import os
import subprocess
import time

import requests

from . import config, quota

LAST_VOICE = ""  # শেষ ভিডিওতে কোন কণ্ঠ ব্যবহার হল (নিয়ন্ত্রণ কেন্দ্রে দেখানোর জন্য)


class GeminiWait(Exception):
    """Gemini কণ্ঠ এখন নেই — আসল ভিডিওতে Microsoft কণ্ঠে বানানো হয় না, পরে আবার চেষ্টা হয়।"""

TTS_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_TTS_MODELS", "gemini-3.1-flash-tts-preview,gemini-2.5-flash-preview-tts,gemini-2.5-flash-tts").split(",")
    if m.strip()]

STYLE = ("Read the following Bengali text aloud in natural West Bengal (Kolkata) Bengali, as a warm, heartfelt, "
         "emotional male storyteller of a small charity that feeds poor people — sincere and moving, gentle at the "
         "touching moments, rising with hope and energy when thanking donors and asking people to help, small natural "
         "pauses, clear pronunciation, dignified (never begging, never melodramatic), never robotic or flat. "
         "Read EVERY word of EVERY paragraph — never skip, shorten or summarise anything, read every name and "
         "number in full. Between paragraphs (where you see '...') pause for about one full second:\n\n")


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def gemini_speak(text, voice_name, path):
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY নেই")
    body = {
        "contents": [{"role": "user", "parts": [{"text": STYLE + text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }
    last = None
    for model in TTS_MODELS:
        for attempt in range(4):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body, timeout=180)
            quota.record(model, r.status_code, r.text[:2000] if r.status_code != 200 else "")
            if r.status_code == 200:
                cand = (r.json().get("candidates") or [{}])[0]
                parts = (cand.get("content") or {}).get("parts") or []
                if not parts:  # কখনো কখনো শব্দ ছাড়াই ফেরত দেয় (finishReason OTHER/SAFETY) — এই অংশটা আবার চেষ্টা
                    last = f"{model}: খালি উত্তর ({cand.get('finishReason', '?')})"
                    if attempt >= 1:
                        break  # দু'বার খালি — এই টুকরো ছোট ভাগে চেষ্টা হবে
                    print(f"  [কণ্ঠ] {last} — আবার চেষ্টা")
                    time.sleep(10)
                    continue
                data = next((p["inlineData"] for p in parts if "inlineData" in p), None)
                if not data:
                    last = f"{model}: শব্দ আসেনি"
                    break
                pcm = path.with_suffix(".pcm")
                pcm.write_bytes(base64.b64decode(data["data"]))
                rate = 24000
                mime = data.get("mimeType", "")
                if "rate=" in mime:
                    rate = int(mime.split("rate=")[1].split(";")[0])
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1",
                                "-i", str(pcm), "-af",
                                # মাঝের লম্বা চুপ (কখনো ১০–১৫ সেকেন্ড আসে) ছেঁটে আধ সেকেন্ডের মতো রাখা
                                "silenceremove=stop_periods=-1:stop_duration=0.8:stop_threshold=-45dB:stop_silence=0.45,"
                                "silenceremove=start_periods=1:start_threshold=-50dB,"
                                "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                                "-ar", "44100", "-b:a", "192k", str(path)], check=True)
                pcm.unlink(missing_ok=True)
                return duration(path)
            last = f"{model}: HTTP {r.status_code} {r.text[:300]}"
            daily = r.status_code == 429 and ("PerDay" in r.text or "per day" in r.text.lower() or "_requests" in r.text)
            if daily:
                print(f"  [কণ্ঠ] {model}: আজকের ফ্রি সীমা শেষ — পরের মডেল")
                break
            if r.status_code == 429 or r.status_code >= 500:
                wait = 25 * (attempt + 1)
                print(f"  [কণ্ঠ] সীমা/ব্যস্ত — {wait} সেকেন্ড পরে আবার ({model})")
                time.sleep(wait)
                continue
            break  # মডেল নেই/অনুমতি নেই — পরের মডেল
    raise RuntimeError(f"Gemini কণ্ঠ ব্যর্থ: {last}")


async def _edge(text, voice, path, rate):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def edge_speak(text, voice, path, rate="+8%"):
    last = None
    for i in range(3):
        try:
            asyncio.run(_edge(text, voice, path, rate))
            if duration(path) > 0.3:
                return duration(path)
        except Exception as e:
            last = e
    raise RuntimeError(f"Edge কণ্ঠ ব্যর্থ: {last}")


def speak(text, voice, path):
    """voice: 'male' / 'female' / 'gemini:<নাম>' / 'edge:<নাম>'"""
    plan = config.VOICES.get(voice) or [tuple(voice.split(":", 1))]
    last = None
    for engine, name in plan:
        try:
            d = gemini_speak(text, name, path) if engine == "gemini" else edge_speak(text, name, path)
            if d > 0.3:
                return d
        except Exception as e:
            last = e
            print(f"  [কণ্ঠ] {engine}:{name} ব্যর্থ — বিকল্প চেষ্টা করছি ({str(e)[:150]})")
    raise RuntimeError(f"কণ্ঠ তৈরি হলো না: {last}")


def split_by_silence(audio, texts, workdir):
    """একটানা পুরো কণ্ঠকে দৃশ্য অনুযায়ী টুকরো করে (চুপ থাকার জায়গা খুঁজে)।
    ফেরত: প্রতিটা দৃশ্যের mp3 আর দৈর্ঘ্য।"""
    import re
    total = duration(audio)
    p = subprocess.run(["ffmpeg", "-i", str(audio), "-af", "silencedetect=noise=-38dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    gaps = [((a + b) / 2, b - a) for a, b in zip(starts, ends) if 0.3 < a < total - 0.3]
    weights = [max(1, len(t)) for t in texts]
    cum, acc = [], 0
    for w in weights[:-1]:
        acc += w
        cum.append(total * acc / sum(weights))
    cuts, used = [], set()
    for target in cum:  # প্রত্যাশিত জায়গার কাছের সবচেয়ে লম্বা নীরবতা
        best = None
        for i, (mid, length) in enumerate(gaps):
            if i in used or (cuts and mid <= cuts[-1] + 0.5):
                continue
            score = abs(mid - target) - length * 3
            if abs(mid - target) < total * 0.12 and (best is None or score < best[0]):
                best = (score, i, mid)
        if best:
            used.add(best[1])
            cuts.append(best[2])
        else:
            cuts.append(max(target, (cuts[-1] + 0.5) if cuts else target))
    bounds = [0.0] + cuts + [total]
    files, durs = [], []
    for i in range(len(texts)):
        a, b = bounds[i], bounds[i + 1]
        out = workdir / f"voice{i:02d}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(audio),
                        "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
        files.append(out)
        durs.append(duration(out))
    return files, durs


MAX_CPS = 18.0   # এর চেয়ে দ্রুত মানে কথা বাদ পড়েছে (আগের ভালো ভিডিওগুলোতে Charon বাংলায় মোটামুটি ১২–১৫ অক্ষর/সেকেন্ড)
MIN_CPS = 8.0    # এর চেয়ে ধীর মানে কথা বাদ পড়েছে বা টুকরো ভুল জায়গায় কাটা (আগে ৬ ছিল, তাই ধীর-বাদ-পড়া দৃশ্য ধরা পড়ত না)


def _cps(text, dur):
    return len(text.strip()) / max(0.3, dur)


def trim_long_silence(path, workdir):
    """কণ্ঠের ভেতরে ২ সেকেন্ডের বেশি নীরবতা থাকলে ০.৫ সেকেন্ডে নামিয়ে আনা — যাতে মিউজিক একা চলতে না পারে।"""
    out = workdir / (path.stem + "_t.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-af",
                    "silenceremove=stop_periods=-1:stop_duration=2:stop_threshold=-45dB:stop_silence=0.5", str(out)],
                   capture_output=True)
    if out.exists() and duration(out) > 0.3 and duration(out) < duration(path) - 0.3:
        return out
    return path


def speak_all(texts, voice, workdir, chunk=9):
    global LAST_VOICE
    """পুরো স্ক্রিপ্ট কম অনুরোধে — Gemini-র দৈনিক ফ্রি সীমা বাঁচাতে।
    শেষের অংশ (দানের অনুরোধ, ফোন নম্বর) সবসময় আলাদা অনুরোধে, যাতে কখনো বাদ না পড়ে।
    কণ্ঠ তৈরির পর মাপা হয়: কথা বাদ পড়লে বা ভুল জায়গায় কাটা হলে সেই দৃশ্যগুলো আলাদা আলাদা করে আবার পড়ানো হয়।
    না পারলে দৃশ্য ধরে ধরে বিকল্প কণ্ঠে।"""
    plan = config.VOICES.get(voice) or [tuple(voice.split(":", 1))]
    engine, name = plan[0]
    if engine == "gemini":
        try:
            files, durs = [None] * len(texts), [0.0] * len(texts)

            def one(i, tries=2):
                """একটা দৃশ্য আলাদা করে পড়ানো, পুরোটা পড়া হয়েছে কি না দেখে"""
                p = workdir / f"voice{i:02d}.mp3"
                best = None
                for t in range(tries):
                    gemini_speak(texts[i].strip(), name, p)
                    d = duration(p)
                    best = d
                    if MIN_CPS <= _cps(texts[i], d) <= MAX_CPS:
                        break
                    print(f"  [কণ্ঠ] দৃশ্য {i + 1}: কথা বাদ পড়েছে বা অস্বাভাবিক ধীর ({_cps(texts[i], d):.0f} অক্ষর/সে.) — আবার")
                files[i], durs[i] = p, best

            def do(c, part, depth=0):
                if len(part) == 1:
                    one(c)
                    return
                joined = "\n\n...\n\n".join(t.strip() for t in part)
                full = workdir / f"voice_full{c:02d}_{depth}.mp3"
                try:
                    gemini_speak(joined, name, full)
                except Exception as e:
                    if len(part) > 2 and depth < 2:  # বড় টুকরো না চললে ছোট দুই ভাগে
                        print(f"  [কণ্ঠ] {len(part)}টা দৃশ্য একসাথে হলো না ({str(e)[:120]}) — ছোট ভাগে চেষ্টা")
                        h = len(part) // 2
                        do(c, part[:h], depth + 1)
                        do(c + h, part[h:], depth + 1)
                        return
                    raise
                total_cps = _cps(" ".join(part), duration(full))
                if total_cps > MAX_CPS:
                    print(f"  [কণ্ঠ] {len(part)}টা দৃশ্য একসাথে পড়াতে কথা বাদ পড়েছে ({total_cps:.0f} অক্ষর/সে.) — "
                          "প্রতিটা দৃশ্য আলাদা করে পড়ানো হচ্ছে")
                    for j in range(len(part)):
                        one(c + j)
                    return
                sub = workdir / f"split{c:02d}_{depth}"
                sub.mkdir(exist_ok=True)
                f, d = split_by_silence(full, part, sub)
                bad = [j for j, (t, dd) in enumerate(zip(part, d)) if not (MIN_CPS <= _cps(t, dd) <= MAX_CPS + 3)]
                if bad:
                    print(f"  [কণ্ঠ] টুকরো ভুল জায়গায় কাটা হয়েছে (দৃশ্য {', '.join(str(c + j + 1) for j in bad)}) — "
                          "প্রতিটা দৃশ্য আলাদা করে পড়ানো হচ্ছে")
                    for j in range(len(part)):
                        one(c + j)
                    return
                for j, (ff, dd) in enumerate(zip(f, d)):
                    target = workdir / f"voice{c + j:02d}.mp3"
                    ff.replace(target)
                    files[c + j], durs[c + j] = target, dd

            body = len(texts) - 1
            for c in range(0, body, chunk):
                do(c, texts[c:min(c + chunk, body)])
            one(body)  # শেষের দানের ডাক — সবসময় আলাদা
            for i in range(len(texts)):
                nf = trim_long_silence(files[i], workdir)
                if nf != files[i]:
                    print(f"  [কণ্ঠ] দৃশ্য {i + 1}: লম্বা নীরবতা ছেঁটে দেওয়া হল ({durs[i]:.1f} → {duration(nf):.1f} সে.)")
                    files[i], durs[i] = nf, duration(nf)
            for i, t in enumerate(texts):
                print(f"    দৃশ্য {i + 1}: {durs[i]:.1f} সে. · {_cps(t, durs[i]):.1f} অক্ষর/সে.")
            print(f"  [কণ্ঠ] Gemini {name} ✓ ({len(texts)}টা দৃশ্য)")
            LAST_VOICE = f"Gemini {name}"
            return files, durs
        except Exception as e:
            print(f"  [কণ্ঠ] Gemini কণ্ঠ এখন পাওয়া গেল না — বিকল্প কণ্ঠ ব্যবহার হচ্ছে ({str(e)[:200]})")
    if os.environ.get("TEST") != "1" and os.environ.get("PREVIEW") != "1":
        raise GeminiWait("Gemini কণ্ঠ এখন পাওয়া যাচ্ছে না")
    files, durs = [], []
    for i, t in enumerate(texts):
        p = workdir / f"voice{i:02d}.mp3"
        fb = [x for x in plan if x[0] == "edge"] or [("edge", "bn-IN-BashkarNeural")]
        durs.append(edge_speak(t, fb[0][1], p))
        files.append(p)
    LAST_VOICE = f"ব্যাকআপ: Microsoft {fb[0][1].split('-')[-1].replace('Neural', '')}"
    return files, durs
