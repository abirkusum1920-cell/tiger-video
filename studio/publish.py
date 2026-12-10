"""তৈরি ভিডিও YouTube-এ পোস্ট করা।

ব্যবহার: python -m studio.publish out/<ফোল্ডার>
Privacy আসে YT_PRIVACY থেকে (ডিফল্ট public)। ফলাফল লেখা হয় <ফোল্ডার>/youtube.json-এ।
"""
import json
import os
import sys
import time
from pathlib import Path

from studio import youtube


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


def main(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    privacy = (os.environ.get("YT_PRIVACY") or "public").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "public"
    title = info["title"]
    desc = info.get("description") or (d / "seo_bn.txt").read_text(encoding="utf-8")[:4000]
    tags = list(info.get("tags") or [])
    if info.get("kind") == "short":
        if "#shorts" not in (title + desc).lower():
            desc = desc.rstrip() + " #Shorts"
        tags = ["Shorts"] + tags
    tags = ["TIGER Trust", "সিউড়ি"] + tags

    ch = youtube.my_channel()
    ch_title = str((ch.get("snippet") or {}).get("title", ""))
    if "tiger" not in ch_title.lower().replace(".", ""):
        raise youtube.YTError(f"ভুল চ্যানেলের চাবি — এটা \"{ch_title}\" চ্যানেল, TIGER ট্রাস্টের নয়। কিছু আপলোড করা হয়নি।")
    v = youtube.upload(d / "video.mp4", title, desc, tags, privacy=privacy, ai_synthetic=False)
    result = {"video_id": v["id"], "url": v["url"], "asked_privacy": privacy}
    try:
        youtube.set_thumbnail(v["id"], d / "thumbnail.jpg")
        result["thumbnail"] = "ok"
    except youtube.YTError as e:
        result["thumbnail"] = f"হয়নি: {e}"[:300]
    pl_url = ""
    if info.get("series"):
        try:
            pid = youtube.series_playlist(info["series"])
            youtube.add_to_playlist(pid, v["id"])
            pl_url = f"https://www.youtube.com/playlist?list={pid}"
            result["playlist"] = pl_url
        except youtube.YTError as e:
            result["playlist"] = f"হয়নি: {e}"[:200]
    first = info.get("pinned_comment") or ""
    if info.get("end_question") and info["end_question"] not in first:
        first = (info["end_question"] + " 👇 কমেন্টে লিখুন!\n\n" + first).strip()
    if pl_url:
        first += f"\n\n📚 \"{info['series']}\"-এর সব পর্ব একসাথে: {pl_url}"
    if info.get("next_tease") and info["next_tease"] not in first:
        first = first.strip() + f"\n\n🔜 পরের পর্বে: {info['next_tease']} — ফলো করে রাখুন!"
    info["pinned_comment"] = first.strip()
    if info.get("pinned_comment"):
        try:
            youtube.post_comment(v["id"], info["pinned_comment"])
            result["first_comment"] = "ok"
        except youtube.YTError as e:
            result["first_comment"] = f"হয়নি: {e}"[:300]

    time.sleep(20)
    st = (youtube.video_status(v["id"]) or {}).get("status", {})
    result["actual_privacy"] = st.get("privacyStatus")
    result["upload_status"] = st.get("uploadStatus")
    result["reject_reason"] = st.get("rejectionReason") or st.get("failureReason")
    (d / "youtube.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [f"### 📺 YouTube-এ আপলোড হয়েছে: {title}", f"লিংক: {v['url']}",
             f"অবস্থা: চাওয়া হয়েছিল **{privacy}**, এখন আছে **{result['actual_privacy']}**"]
    if privacy != "private" and result["actual_privacy"] == "private":
        lines.append("⚠️ Google এখনো এই অ্যাপকে যাচাই (Audit) করেনি, তাই ভিডিও Private-এ আটকে রাখা হয়েছে। "
                     "Audit পাস হলে পরের ভিডিওগুলো নিজে থেকেই Public হবে।")
    lines.append(f"থাম্বনেইল: {result['thumbnail']} · প্রথম কমেন্ট: {result.get('first_comment', '—')}"
                 f" · Playlist: {result.get('playlist', '—')}")
    summary("\n\n".join(lines))
    return result


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except youtube.YTError as e:
        summary(f"### ❌ YouTube আপলোড হয়নি\n{e}")
        sys.exit(1)
