"""পোস্টের ফল state/videos.json-এ লিখে রাখা (পরের দিন Short না বড়, ঠিক করতে এটাই দেখা হয়)।"""
import json
import os
import sys
from pathlib import Path

from . import config


def main(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    row = {"made_at": info.get("made_at"), "kind": info.get("kind"), "title": info.get("title"),
           "angle": info.get("angle"), "seconds": info.get("seconds"), "test": info.get("test"),
           "hold": info.get("hold") or ""}
    for name in ("youtube", "facebook", "instagram"):
        p = d / f"{name}.json"
        if p.exists():
            j = json.loads(p.read_text(encoding="utf-8"))
            row[name] = j.get("url") or j.get("permalink") or j.get("skipped") or j.get("video_id")
    if os.environ.get("RELEASE_TAG"):
        row["release"] = os.environ["RELEASE_TAG"]
    p = config.STATE / "videos.json"
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        rows = []
    # একই ভিডিওর সারি থাকলে নতুন তথ্য দিয়ে আপডেট করা হয় (সন্ধ্যা ৭টার পোস্ট-কাজ এভাবে লেখে)
    old = next((x for x in rows if x.get("made_at") == row["made_at"]), None)
    if old is not None:
        for k, v in row.items():
            if v not in (None, ""):
                old[k] = v
        row = old
    else:
        rows.append(row)
    row["posted"] = bool(row.get("youtube") or row.get("facebook")) and not row.get("test")
    if row["posted"] and not row.get("posted_at"):
        from datetime import datetime, timedelta
        row["posted_at"] = (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M")
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(rows[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
