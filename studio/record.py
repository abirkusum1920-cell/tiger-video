"""পোস্টের ফল state/videos.json-এ লিখে রাখা (পরের দিন Short না বড়, ঠিক করতে এটাই দেখা হয়)।"""
import json
import sys
from pathlib import Path

from . import config


def main(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    row = {"made_at": info.get("made_at"), "kind": info.get("kind"), "title": info.get("title"),
           "angle": info.get("angle"), "seconds": info.get("seconds"), "test": info.get("test")}
    for name in ("youtube", "facebook", "instagram"):
        p = d / f"{name}.json"
        if p.exists():
            j = json.loads(p.read_text(encoding="utf-8"))
            row[name] = j.get("url") or j.get("permalink") or j.get("skipped") or j.get("video_id")
    row["posted"] = bool(row.get("youtube") or row.get("facebook")) and not info.get("test")
    p = config.STATE / "videos.json"
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        rows = []
    rows.append(row)
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(rows[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
