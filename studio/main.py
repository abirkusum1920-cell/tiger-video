"""একটা ভিডিও তৈরি: খাতা → গল্প → কণ্ঠ → নিজের ছবি/ভিডিও → মিউজিক → MP4 + থাম্বনেইল + তথ্য।

ব্যবহার: python -m studio.main --kind auto|short|long [--angle X] [--test]
"""
import argparse
import json
import re
import math
import os
import random
import shutil
import sys
from datetime import datetime
from pathlib import Path

from . import notes as notesmod, config, donor, feed as feedmod, media, music, music_library, render, tts, writer

SINGLE_LINES = ["আপনার দানে ভরে উঠছে অসহায়ের থালা", "আপনার ভালোবাসায় জ্বলছে শুক্রবারের উনুন",
                "আপনার দানে একবেলা পেট ভরল অনেকের", "আপনার মতো মানুষই আমাদের শক্তি"]


def load_state(name, default):
    try:
        return json.loads((config.STATE / name).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_state(name, data):
    config.STATE.mkdir(exist_ok=True)
    (config.STATE / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def pick_kind(kind):
    if kind in ("short", "long"):
        return kind
    vids = [v for v in load_state("videos.json", []) if not v.get("test")]
    last = vids[-1]["kind"] if vids else "long"
    return "long" if last == "short" else "short"


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


def fit_lengths(kind, voice_durs, n_body, protect=()):
    """দৈর্ঘ্য নিয়মের মধ্যে রাখা। ফেরত: (scene_durs, tempo, keep_indexes)"""
    f = config.FORMATS[kind]
    gap = 0.35 if kind == "short" else 0.55
    tail = 1.8
    keep = list(range(len(voice_durs)))
    tempo = 1.0
    total = sum(voice_durs) + gap * len(voice_durs) + tail
    if total > f["max_sec"] - 1:
        tempo = min(1.12, total / (f["max_sec"] - 1))
    durs = [d / tempo + gap for d in voice_durs]
    while sum(durs[i] for i in keep) + tail > f["max_sec"] - 0.5 and n_body > 3:
        # মাঝখানের দৃশ্য বাদ (প্রথম দুটো আর শেষের অংশ থাকে)
        body = [i for i in keep if i < n_body and i not in protect]
        if len(body) <= 3:
            break
        keep.remove(body[len(body) // 2 + 1] if len(body) > 4 else body[-1])
    total = sum(durs[i] for i in keep) + tail
    if total > f["max_sec"] - 0.5:  # দাতাদের অংশ বাদ দেওয়া যায় না — তাহলে একটু দ্রুত
        extra = min(1.2, tempo * total / (f["max_sec"] - 1)) / tempo
        tempo *= extra
        durs = [d / extra if i in keep else d for i, d in enumerate(durs)]
        total = sum(durs[i] for i in keep) + tail
    if total < f["min_sec"]:
        body = [i for i in keep if i < n_body]
        extra = min((f["min_sec"] - total + 0.5) / max(1, len(body)), 1.5 if kind == "short" else 2.0)
        for i in body:
            durs[i] += extra
    durs[keep[-1]] += tail
    return durs, tempo, keep


MIN_LONG_SHOTS = 35   # বড় ভিডিওর জন্য অন্তত এতগুলো আড়াআড়ি দৃশ্য লাগবে


def make(kind="auto", angle="", test=False, voice="male", out_root=None, donor_test=False, preview=False):
    kind = pick_kind(kind)
    cat = media.sync()
    notesmod.attach(cat, notesmod.load())
    if kind == "long":
        land = media.usable_shots(cat, "land", 7.0)
        if land < MIN_LONG_SHOTS:
            summary(f"### ℹ️ আড়াআড়ি ছবি/ভিডিও কম ({land}টা দৃশ্য, দরকার অন্তত {MIN_LONG_SHOTS}টা) — "
                    "তাই আজ বড় ভিডিওর বদলে Short তৈরি হচ্ছে। শুক্রবারে ফোন আড়াআড়ি ধরে কিছু ছবি/ভিডিও তুলুন।")
            kind = "short"
    orient = "land" if kind == "long" else "port"
    fmt = config.FORMATS[kind]
    stamp = datetime.now(media.IST).strftime("%Y%m%d-%H%M%S")
    out = Path(out_root or config.OUT) / f"{stamp}-{kind}"
    work = config.WORK / stamp
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    render.check_text_engine()
    print(f"🎬 ধরন: {'Short' if kind == 'short' else 'বড় ভিডিও'}")

    data, src = feedmod.load(test=test)
    if donor_test:
        data = dict(data, donor_mode=True)
    print(f"📒 খাতার তথ্য: {src} ({data.get('generated_at')})")

    shot_sec = 5.0 if kind == "short" else 7.0
    target = 55 if kind == "short" else 450
    shots_needed = int(target / shot_sec) + 2
    lf = feedmod.last_friday(data) or {}
    prefer = [lf.get("date")] if lf.get("date") else []
    fresh, old = media.pick(cat, shots_needed, shot_sec, prefer_dates=prefer, seed=int(stamp[:8]), orient=orient)
    print(f"🖼️ নতুন (সম্প্রতি ব্যবহার হয়নি) দৃশ্য: {len(fresh)} · দরকার প্রায় {shots_needed}")
    if not fresh and not old:
        raise RuntimeError("Drive ফোল্ডারে ব্যবহারযোগ্য কোনো ছবি/ভিডিও নেই")

    # ---- দাতা সম্মান ভিডিও (অ্যাপে সুইচ চালু থাকলে) ----
    honour, cards, donor_photo, photo_notes = [], {}, None, []
    if data.get("donor_mode") and data.get("donations"):
        profiles = donor.load_profiles(work)
        honour = donor.choose(kind, data, profiles)
        if honour:
            print(f"🎖️ দাতা সম্মান ভিডিও: {', '.join(d['name'] for d in honour)}")
            for i, d in enumerate(honour):
                ph = (profiles.get(d["id"]) or {}).get("photo")
                donor_photo = donor_photo or ph
                cards[i] = render.donor_feature_card(work / f"dc{i}.jpg", kind, d["name"],
                                                     "দান: " + donor.taka(d["total"]), ph)
            dates = sorted({it["date"] for d in honour for it in d["items"]} |
                           {f["date"] for d in honour for f in donor.following_fridays(data, d)})
            fresh, old = media.pick(cat, shots_needed, shot_sec, prefer_dates=dates, seed=int(stamp[:8]), orient=orient)
            photo_notes = notesmod.choose(fresh + old, kind) if kind == "long" else []
            script = donor.write(kind, honour, data, profiles, photo_notes)
            ang = "donor"
        else:
            print("🎖️ দাতা সম্মান চালু, কিন্তু নতুন কোনো দাতা নেই — আজ সাধারণ ভিডিও")

    donor_names, donor_photos = [], {}
    if not honour:
        photo_notes = notesmod.choose(fresh + old, kind)
        if len(fresh) < shots_needed:
            donor_names = feedmod.week_donors(data, limit=4 if kind == "short" else 24)
            if donor_names:
                print(f"🙏 ছবি কম — দাতাদের নামের পর্দা থাকবে ({len(donor_names)} জন)")
        donor_secs = round(len(donor_names) * (2.0 if kind == "short" else 2.6) + 3) if donor_names else 0
        if donor_names:
            def _norm(x):
                return re.sub(r"\s+", " ", str(x or "")).strip().lower()
            profs = donor.load_profiles(work)
            byname = {_norm(p["name"]): p["photo"] for p in profs.values() if p.get("photo")}
            donor_photos = {nm: byname.get(_norm(nm)) for nm in donor_names if byname.get(_norm(nm))}
            if donor_photos:
                print(f"🖼️ দাতার নিজের ছবি আছে: {', '.join(donor_photos)}")

        recent = load_state("angles.json", {}).get(kind, [])
        ang = writer.choose_angle(kind, data, recent, angle)
        print(f"✍️ গল্পের বিষয়: {ang}")
        script = writer.write(kind, ang, data, donor_names, donor_secs, photo_notes)
    if photo_notes:
        print(f"📝 বিবরণওয়ালা ছবি: {len(photo_notes)}টা · কণ্ঠে বলা হবে: "
              f"{sum(1 for sc in script['scenes'] if sc.get('photo'))}টা দৃশ্যে")
    forced = {p["key"]: p["entry"] for p in photo_notes}

    texts = [s["text"] for s in script["scenes"]]
    moods = [s.get("mood", "hopeful") for s in script["scenes"]]
    n_body = len(texts)
    has_donor = bool(donor_names and script.get("donor_praise"))
    if has_donor:
        texts.append(script["donor_praise"])
        moods.append("uplifting")
    texts.append(script["closing"])
    moods.append("hopeful")

    vfiles, vdurs = tts.speak_all(texts, voice, work, chunk=9 if kind == "short" else 8)
    protect = {i for i, sc in enumerate(script["scenes"]) if "donor" in sc or "photo" in sc}
    durs, tempo, keep = fit_lengths(kind, vdurs, n_body, protect)
    print(f"🔊 কণ্ঠ: {tts.LAST_VOICE} · মোট {sum(durs[i] for i in keep):.1f} সে. (গতি ×{tempo:.2f})")
    hold = "" if tts.LAST_VOICE.startswith("Gemini") else f"Gemini কণ্ঠ পাওয়া যায়নি ({tts.LAST_VOICE}) — ভিডিও পোস্ট আটকানো হল, দেখে নিন"
    if hold:
        print("⏸️", hold)

    # ---- দৃশ্য সাজানো ----
    pool = fresh + old
    rnd = random.Random(stamp)
    used_ids, clips, shot_log = [], [], []
    thumb_src = None
    k = 0

    last_item = [None]
    said_ids = []
    shown = {}  # কোন ছবি/ভিডিও কতবার এসেছে — এক ভিডিওতে একই জিনিস দুবারের বেশি নয় (না পারলে তবেই)

    def next_media():
        nonlocal pool
        if not pool:
            pool = fresh + old
            rnd.shuffle(pool)
        for idx, e in enumerate(pool):
            if shown.get(e["item"]["id"], 0) < 2 and (not clips or e["item"]["id"] != last_item[0]):
                return pool.pop(idx)
        return pool.pop(0)

    def media_shot(dur, tries=0, want=None, badge=None):
        nonlocal k, thumb_src
        if want is not None:
            e = want
            if e in pool:
                pool.remove(e)
        else:
            e = next_media()
        it = e["item"]
        shown[it["id"]] = shown.get(it["id"], 0) + 1
        last_item[0] = it["id"]
        try:
            path, mk = media.prepare(e)
        except Exception as ex:
            print(f"  ⚠️ {it['name']} আনা গেল না ({str(ex)[:100]}) — পরেরটা")
            if tries >= 6:
                raise RuntimeError("পরপর কয়েকটা ছবি/ভিডিও Drive থেকে আনা গেল না") from ex
            return media_shot(dur, tries + 1, badge=badge)
        clip = work / f"c{k:03d}.mp4"
        ov = None
        if it.get("date"):
            ov = render.date_png(work / f"d{k:03d}.png", kind, media.bn_date(it["date"]))
        if badge:
            ov = render.merge_overlays([ov, badge], work / f"o{k:03d}.png")
        if mk == "video":
            sd = float(it.get("dur") or render.duration(path))
            cap = media.capacity(it, shot_sec)
            span = max(0.0, sd - dur)
            off = min(span, span * e["part"] / max(1, cap - 1)) if cap > 1 else rnd.uniform(0, min(span, 4))
            render.video_clip(path, dur, kind, clip, off, ov, sd)
        else:
            render.photo_clip(path, dur, kind, clip, k, ov, work)
            if thumb_src is None:
                thumb_src = path
        used_ids.append(it["id"])
        shot_log.append({"file": it["name"], "date": it.get("date"), "sec": round(dur, 2)})
        k += 1
        return clip

    body_keep = [i for i in keep if i < n_body]
    for i in keep:
        d = durs[i]
        if i < n_body and script["scenes"][i].get("donor") in cards:
            card = cards[script["scenes"][i]["donor"]]
            ct = d if (kind == "short" or d <= 9) else 5.0
            clips.append(render.still_clip(card, ct, kind, work / f"c{k:03d}.mp4"))
            k += 1
            if d - ct > 0.5:
                n = max(1, round((d - ct) / shot_sec))
                for j in range(n):
                    c = media_shot((d - ct) / n)
                    if c:
                        clips.append(c)
        elif i < n_body:
            n = max(1, round(d / shot_sec))
            want = forced.get(script["scenes"][i].get("photo"))
            if want:
                said_ids.append(want["item"]["id"])
            for j in range(n):
                c = media_shot(d / n, want=want if j == 0 else None)
                if c:
                    clips.append(c)
        elif has_donor and i == n_body:
            # দাতাদের অংশ: নামের কার্ডের পর্দা নয় — কাজের ছবি/ভিডিও চলে।
            # Short: দাতার নিজের ছবি থাকলে শুধু সেই ছবি; বড় ভিডিও: কাজের ছবির ওপর ছোট কার্ডে নাম (আর ছবি থাকলে ছবি)।
            each = d / len(donor_names)
            for nm in donor_names:
                photo = donor_photos.get(nm)
                if kind == "short":
                    if photo:
                        clips.append(render.photo_clip(photo, each, kind, work / f"c{k:03d}.mp4", k, None, work))
                        k += 1
                    else:
                        c = media_shot(each)
                        if c:
                            clips.append(c)
                else:
                    badge = render.name_badge(work / f"b{k:03d}.png", kind, nm, photo)
                    n2 = max(1, round(each / 6.0))
                    for _ in range(n2):
                        c = media_shot(each / n2, badge=badge)
                        if c:
                            clips.append(c)
        else:  # শেষের দানের ডাক
            logo_t = min(4.5, d * 0.4)
            num_t = min(4.0, max(0.0, d - logo_t))
            pre = max(0.0, d - logo_t - num_t)
            if pre >= 1.5:
                n = max(1, round(pre / shot_sec))
                for j in range(n):
                    c = media_shot(pre / n)
                    if c:
                        clips.append(c)
            else:
                num_t += pre
            if num_t > 0.2:
                png = render.end_card(work / f"e{k:03d}.jpg", kind, with_logo=False)
                clips.append(render.still_clip(png, num_t, kind, work / f"c{k:03d}.mp4", zoom=False))
                k += 1
            png = render.end_card(work / f"e{k:03d}.jpg", kind, with_logo=True)
            clips.append(render.still_clip(png, logo_t, kind, work / f"c{k:03d}.mp4", fade_in=0.5, zoom=False))
            k += 1

    # ---- মিউজিক আর শব্দ ----
    kd = [durs[i] for i in keep]
    km = [moods[i] for i in keep]
    recent_tracks = [t for v in load_state("music.json", [])[-5:] for t in v]
    mpath, tracks = music_library.build(km, kd, work / "music.wav", max_segments=2 if kind == "short" else 5,
                                        recent=recent_tracks)
    if not mpath:
        mpath = music.make(sum(kd), [], work / "music.wav", seed=int(stamp[-6:]), calm=True)
        tracks = []
    audio = render.build_audio([vfiles[i] for i in keep], kd, mpath, work / "audio.m4a", work, tempo=tempo)
    video = render.concat_video(clips, audio, out / "video.mp4", work)
    secs = render.duration(video)

    # ---- থাম্বনেইল ----
    if donor_photo:
        thumb_src = donor_photo
    if thumb_src is None:
        frame = work / "frame.jpg"
        render.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5", "-i", video, "-frames:v", "1", frame])
        thumb_src = frame
    render.thumbnail(thumb_src, script.get("thumb_text") or script["title"], out / "thumbnail.jpg",
                     vertical=(kind == "short"))

    credit = music_library.credit_line(tracks)
    desc = script["description"] + (f"\n\n{credit}" if credit else "")
    info = {"title": script["title"], "description": desc, "tags": script["tags"], "kind": kind,
            "angle": ang, "writer": script.get("writer"), "voice": tts.LAST_VOICE, "seconds": round(secs, 1),
            "donor_cards": donor_names if has_donor else [], "honoured": [d["name"] for d in honour], "shots": shot_log, "test": bool(test or preview or data.get("test")),
            "feed_time": data.get("generated_at"), "made_at": stamp, "media_ids": sorted(set(used_ids)),
            "hold": hold}
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    script_md = [f"# {script['title']}", "", f"ধরন: {kind} · বিষয়: {ang} · {secs:.1f} সেকেন্ড", ""]
    for n, i in enumerate(keep):
        script_md.append(f"{n + 1}. ({moods[i]}) {texts[i]}")
    (out / "script_bn.md").write_text("\n".join(script_md), encoding="utf-8")

    if not info["test"]:
        media.mark_used(cat, used_ids)
        if said_ids:
            media.mark_note_said(cat, said_ids)
        if honour:
            donor.mark_featured([d["id"] for d in honour])
        st = load_state("angles.json", {})
        st[kind] = (st.get(kind, []) + [ang])[-10:]
        save_state("angles.json", st)
        if tracks:
            save_state("music.json", (load_state("music.json", []) + [tracks])[-20:])
    summary(f"### 🎬 তৈরি: {script['title']}\n{'Short' if kind == 'short' else 'বড় ভিডিও'} · {secs:.0f} সেকেন্ড · "
            f"দৃশ্য {len(clips)}টা · গল্প: {script.get('writer')} · কণ্ঠ: {tts.LAST_VOICE}"
            + (f" · দাতার নামের পর্দা: {len(donor_names)} জন" if has_donor else ""))
    shutil.rmtree(work, ignore_errors=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="auto")
    ap.add_argument("--angle", default="")
    ap.add_argument("--voice", default="male")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--donor", action="store_true", help="পরীক্ষা: দাতা সম্মান ভিডিও")
    ap.add_argument("--preview", action="store_true", help="আসল খাতার তথ্যে নমুনা ভিডিও — হিসাবে ধরা হবে না")
    a = ap.parse_args()
    try:
        o = make(a.kind, a.angle, a.test, a.voice, donor_test=a.donor, preview=a.preview)
        print("OUT=" + str(o))
        gh = os.environ.get("GITHUB_ENV")
        if gh:
            with open(gh, "a") as f:
                f.write(f"OUT_DIR={o}\n")
    except Exception as e:
        summary(f"### ❌ ভিডিও তৈরি হয়নি\n{e}")
        raise
