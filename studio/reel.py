"""নমুনা রিল: ট্রাস্টের খাড়া (উল্লম্ব) ভিডিও + একটি রসিদ, বাংলা পুরুষ কণ্ঠ।
শুধু হাতে চালানো হয়। কোথাও পোস্ট করে না — ফাইল একটি রিলিজে রাখে, যাতে নামানো যায়।"""
import json
import os
import random
import shutil
from pathlib import Path

from . import config, media, music_library, render, tts

LINES = [
    "আপনি কি কখনো দান করে রসিদ নিয়েছেন?",
    "অনেকেই রসিদ নেন না। কিন্তু রসিদ দানের প্রমাণ।",
    "আমরা দান পেলে রসিদ দিই। রসিদ আপনার হোয়াটসঅ্যাপে পাঠানো হয়।",
    "রসিদে দানের তারিখ ও তথ্য থাকে। সেটি আপনি নিজের কাছে রাখতে পারেন।",
    "আমরা চাই, আপনার দেওয়া প্রতিটি টাকার হিসাব স্পষ্ট থাকুক।",
    "সিউড়ি ও আশেপাশে আমরা অন্নসেবা করি। সেখানে প্রতিদিন অনেক মানুষ খাবার পান। থালাপিছু খরচ ৫০ থেকে ৬০ টাকা।",
    "আপনিও এই সেবায় যুক্ত হতে পারেন। দান করুন, আর রসিদ নিন।",
    "ফোন করুন ৯৮৩২৮৯৯৩০৯ নম্বরে।",
    "ভালো লাগলে পেজটি ফলো করুন।",
]
RECEIPT_LINES = {1, 2, 3}          # এই তিনটি বাক্যের সময় একটি রসিদ দেখানো হবে
END_LINE = len(LINES) - 1          # শেষ বাক্যের সময় শেষের পর্দা
MOODS = ["emotional"] * 4 + ["hopeful"] * 3 + ["uplifting", "hopeful"]
RECEIPT_NAME = "রসিদ নমুনা"   # ড্রাইভ ফোল্ডারে এই নামে শুরু হওয়া ছবি — শুধু নমুনা রিলে ব্যবহার হয়
OUT = Path(os.environ.get("REEL_OUT", "reel_out"))


def vertical_clips(n):
    """খাড়া ভিডিও থেকে n টা বেছে নেয় — আগে যেগুলো কখনো ব্যবহার হয়নি।"""
    cat = media.load_catalog()
    items = [v for v in (cat.values() if isinstance(cat, dict) else cat)
             if v.get("kind") == "video" and not v.get("gone")
             and v.get("w", 0) and v.get("h", 0) and v["h"] > v["w"]]
    fresh = [v for v in items if not v.get("used")]
    old = [v for v in items if v.get("used")]
    random.shuffle(fresh)
    random.shuffle(old)
    pool = fresh + old
    if len(pool) < 3:
        raise RuntimeError(f"খাড়া ভিডিও যথেষ্ট নেই ({len(pool)}টা)")
    return pool[:n]


def video_piece(src, dur, out):
    """খাড়া ভিডিওর একটা অংশ: ঠিক ওই সময়ের, ১০৮০x১৯২০।"""
    f = config.FORMATS["short"]
    w, h, fps = f["w"], f["h"], config.FPS
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps},"
          f"fade=t=in:st=0:d=0.3")
    render.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src,
                "-t", f"{dur:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", out])
    return out


def sheets():
    """খাড়া ভিডিওগুলোর ফ্রেম দেখার জন্য ছবি-তালিকা (কোনটায় মানুষ খাচ্ছে, দেখার জন্য)।"""
    OUT.mkdir(exist_ok=True)
    cat = media.load_catalog()
    items = [v for v in (cat.values() if isinstance(cat, dict) else cat)
             if v.get("kind") == "video" and not v.get("gone") and v.get("h", 0) > v.get("w", 0)]
    rows = []
    for v in items:
        p = media.fetch(v)
        d = render.duration(p)
        frames = []
        for k in range(6):
            t = d * (k + 0.5) / 6
            fo = OUT / f"f_{v['name']}_{k}.jpg"
            render.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(p),
                        "-frames:v", "1", "-vf", "scale=120:-2", str(fo)])
            frames.append(fo)
        rows.append((v["name"], d, frames))
    names = []
    for n, (name, d, frames) in enumerate(rows):
        names.append(f"{n + 1}:{name} ({d:.0f}s)")
        if n % 5 == 4 or n == len(rows) - 1:
            pass
    (OUT / "list.txt").write_text("\n".join(names), encoding="utf-8")
    for start in range(0, len(rows), 5):
        chunk = rows[start:start + 5]
        ins = []
        for _, _, frames in chunk:
            ins += [str(f) for f in frames]
        out = OUT / f"sheet_{start // 5 + 1}.jpg"
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for f in ins:
            cmd += ["-i", f]
        cmd += ["-filter_complex", "".join(f"[{i}:v]" for i in range(len(ins))) +
                f"xstack=inputs={len(ins)}:layout=" + "|".join(
                    f"{(i % 6) * 120}_{(i // 6) * 213}" for i in range(len(ins))) + "[o]",
                "-map", "[o]", "-frames:v", "1", str(out)]
        render.run(cmd)
        for f in ins:
            Path(f).unlink(missing_ok=True)
    print(f"✅ {len(rows)}টা ভিডিওর ছবি-তালিকা তৈরি")


def main():
    if os.environ.get("REEL_MODE") == "sheets":
        return sheets()
    OUT.mkdir(exist_ok=True)
    work = Path("reel_work")
    work.mkdir(exist_ok=True)

    vfiles, vdurs = tts.speak_all(LINES, "male", work, chunk=9)
    if not tts.LAST_VOICE.startswith("Gemini"):
        raise RuntimeError(f"Gemini কণ্ঠ পাওয়া যায়নি ({tts.LAST_VOICE}) — নমুনা বানানো হল না")
    durs = [max(1.5, d) for d in vdurs]
    print(f"🔊 কণ্ঠ: {tts.LAST_VOICE} · মোট {sum(durs):.1f} সে.")

    clips = []
    srcs = vertical_clips(len(LINES))
    receipt = None
    cat = media.sync()
    for v in (cat.values() if isinstance(cat, dict) else cat):
        if v.get("kind") == "photo" and not v.get("gone") and v.get("name", "").startswith(RECEIPT_NAME):
            receipt = v
            break
    receipt_ok = receipt is not None
    receipt_path = media.prepare({"item": receipt})[0] if receipt_ok else None
    shown_receipt = False
    for i, d in enumerate(durs):
        out = work / f"c{i:02d}.mp4"
        if i == END_LINE:
            png = render.end_card(work / f"e{i:02d}.jpg", "short", with_logo=True)
            clips.append(render.still_clip(png, d, "short", out, fade_in=0.5, zoom=False))
        elif i in RECEIPT_LINES and receipt_ok and not shown_receipt:
            clips.append(render.photo_clip(receipt_path, d, "short", out, i, None, work))
            shown_receipt = True
        else:
            v = srcs[i % len(srcs)]
            fetched = media.fetch(v)
            clips.append(video_piece(str(fetched), d, out))
            print(f"  দৃশ্য {i + 1}: {v['name']}")
    if not receipt_ok:
        print("⚠️ রসিদের ছবি পাওয়া যায়নি — রসিদের জায়গায় ভিডিও দেখানো হল")

    mpath, tracks = music_library.build(MOODS, durs, work / "music.wav", max_segments=3, recent=[])
    audio = render.build_audio(vfiles, durs, mpath, work / "audio.m4a", work)
    render.concat_video(clips, audio, OUT / "reel.mp4", work)
    secs = render.duration(OUT / "reel.mp4")
    credit = music_library.credit_line(tracks)
    (OUT / "script_bn.md").write_text(
        "# নমুনা রিল (পোস্ট হবে না)\n\n" + "\n".join(f"{i + 1}. {t}" for i, t in enumerate(LINES))
        + f"\n\nমোট: {secs:.1f} সেকেন্ড" + (f"\n\n{credit}" if credit else ""), encoding="utf-8")
    print(f"✅ নমুনা রিল তৈরি: {OUT / 'reel.mp4'} ({secs:.1f} সে.)")


if __name__ == "__main__":
    main()
