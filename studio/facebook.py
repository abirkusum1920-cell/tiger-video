"""Facebook পেজে (TIGER ট্রাস্ট) ভিডিও পোস্ট।

গোপন চাবি: FB_PAGE_TOKEN — পেজের চাবি, অথবা আপনার (User) কখনো-শেষ-না-হওয়া চাবি।
User চাবি বসালে প্রতিবার সেটা দিয়ে ট্রাস্টের পেজের চাবি নিজে থেকে বের করে নেওয়া হয়।
Short (খাড়া, ৯০ সেকেন্ডের কম) → Reel; বড় ভিডিও → সাধারণ ভিডিও পোস্ট।
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com/v21.0"
# নিরাপত্তা: ভুল পেজের চাবি বসলে অন্য পেজে যেন কিছু পোস্ট না হয়
PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip() or "738312756021988"   # আশার আলো বীরভূম


class FBError(RuntimeError):
    pass


TRUST_NAMES = ("আশার আলো বীরভূম", "tiger")
_TOK = {}


def is_trust(name, pid=""):
    if PAGE_ID:
        return str(pid) == PAGE_ID
    n = str(name or "").lower()
    return any(t.lower() in n for t in TRUST_NAMES)


def token():
    """ট্রাস্টের পেজের চাবি। User চাবি বসানো থাকলে /me/accounts থেকে পেজের চাবি বের করা হয়।"""
    if _TOK.get("t"):
        return _TOK["t"]
    raw = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not raw:
        raise FBError("GitHub secret FB_PAGE_TOKEN নেই")
    try:
        j = requests.get(f"{GRAPH}/me/accounts", timeout=30, params={
            "fields": "id,name,access_token", "limit": 100, "access_token": raw}).json()
    except Exception:
        j = {}
    pages = j.get("data") if isinstance(j, dict) else None
    if isinstance(pages, list) and not j.get("error"):
        hit = [pg for pg in pages if is_trust(pg.get("name"), pg.get("id"))]
        if not hit:
            raise FBError("চাবি দিয়ে ট্রাস্টের পেজ (আশার আলো বীরভূম) পাওয়া গেল না — পাওয়া গেল: "
                          + ", ".join(str(pg.get("name")) for pg in pages))
        _TOK["t"] = hit[0]["access_token"]
    else:
        _TOK["t"] = raw          # এটা নিজেই পেজের চাবি
    return _TOK["t"]


def _ok(r, what):
    try:
        j = r.json()
    except Exception:
        j = {"raw": r.text[:300]}
    if r.status_code >= 300 or (isinstance(j, dict) and j.get("error")):
        err = j.get("error", {}) if isinstance(j, dict) else {}
        detail = " · ".join(str(x) for x in (err.get("error_user_title"), err.get("error_user_msg"),
                                              err.get("error_subcode")) if x)
        raise FBError(f"{what} ব্যর্থ ({r.status_code}): {err.get('message') or str(j)[:300]}"
                      + (f" ({detail})" if detail else ""))
    return j


def page():
    j = _ok(requests.get(f"{GRAPH}/me", params={"fields": "id,name,fan_count,followers_count,link",
                                                 "access_token": token()}, timeout=30), "পেজ তথ্য")
    if not is_trust(j.get("name"), j.get("id")):
        raise FBError(f"ভুল পেজের চাবি বসানো আছে — এটা \"{j.get('name')}\" পেজের চাবি, TIGER ট্রাস্টের নয়। "
                      "কিছু পোস্ট করা হয়নি। FB_PAGE_TOKEN-এ TIGER ট্রাস্টের পেজের চাবি বসান।")
    return j


def post_reel(video_path, description):
    pg = page()
    pid = pg["id"]
    start = _ok(requests.post(f"{GRAPH}/{pid}/video_reels", timeout=60,
                              data={"upload_phase": "start", "access_token": token()}), "Reel শুরু")
    vid, url = start["video_id"], start["upload_url"]
    size = Path(video_path).stat().st_size
    with open(video_path, "rb") as f:
        _ok(requests.post(url, data=f, timeout=900, headers={
            "Authorization": f"OAuth {token()}", "offset": "0", "file_size": str(size)}), "Reel আপলোড")
    _ok(requests.post(f"{GRAPH}/{pid}/video_reels", timeout=60, data={
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
        "description": description[:2200], "access_token": token()}), "Reel প্রকাশ")
    return {"type": "reel", "video_id": vid, "page": pg["name"],
            "url": f"https://www.facebook.com/reel/{vid}"}


def post_video(video_path, title, description, video_url=""):
    pg = page()
    desc = description[:4500]
    try:
        with open(video_path, "rb") as f:
            j = _ok(requests.post(f"https://graph-video.facebook.com/v21.0/{pg['id']}/videos", timeout=1800,
                                  data={"description": (title + "\n\n" + desc)[:4500], "access_token": token()},
                                  files={"source": ("video.mp4", f, "video/mp4")}), "ভিডিও আপলোড")
    except FBError as e:
        if not video_url:
            raise
        # Meta এখন সব ভিডিওকে Reel হিসেবে নেয় — সরাসরি ফাইল না নিলে পাবলিক লিংক থেকে নেওয়ার চেষ্টা
        print(f"⚠️ সরাসরি আপলোড হয়নি ({e}) — এবার লিংক থেকে চেষ্টা করছি")
        j = _ok(requests.post(f"https://graph-video.facebook.com/v21.0/{pg['id']}/videos", timeout=600,
                              data={"file_url": video_url, "description": (title + "\n\n" + desc)[:4500],
                                    "access_token": token()}), "ভিডিও আপলোড (লিংক থেকে)")
    return {"type": "video", "video_id": j.get("id"), "page": pg["name"],
            "url": f"https://www.facebook.com/{pg['id']}/videos/{j.get('id')}"}


def status(video_id):
    j = _ok(requests.get(f"{GRAPH}/{video_id}", timeout=30, params={
        "fields": "status,permalink_url", "access_token": token()}), "অবস্থা")
    return j


PLAY_KEYS = ["fb_reels_total_plays", "blue_reels_play_count", "total_video_views", "total_video_plays"]
REACH_KEYS = ["post_impressions_unique", "total_video_impressions_unique", "fb_reels_replay_count"]


def video_stats(video_id):
    """একটা ভিডিও/Reel-এর হিসাব: plays, reach, likes, comments, shares (যা পাওয়া যায়)।"""
    out = {}
    try:
        j = requests.get(f"{GRAPH}/{video_id}/video_insights", timeout=30,
                         params={"access_token": token()}).json()
        vals = {m.get("name"): (m.get("values") or [{}])[0].get("value") for m in j.get("data", [])}
        for k in PLAY_KEYS:
            if isinstance(vals.get(k), (int, float)):
                out["plays"] = int(vals[k])
                break
        for k in REACH_KEYS[:2]:
            if isinstance(vals.get(k), (int, float)):
                out["reach"] = int(vals[k])
                break
        lk = vals.get("post_video_likes_by_reaction_type")
        if isinstance(lk, dict):
            out["likes"] = int(sum(v for v in lk.values() if isinstance(v, (int, float))))
        sa = vals.get("post_video_social_actions") or vals.get("post_video_social_actions_count_unique")
        if isinstance(sa, dict):
            out["shares"] = int(sa.get("SHARE", sa.get("share", 0)) or 0)
            out.setdefault("comments", int(sa.get("COMMENT", sa.get("comment", 0)) or 0))
        out["_metrics"] = sorted(k for k in vals if k)
    except Exception as e:
        out["_err"] = str(e)[:120]
    try:
        j = requests.get(f"{GRAPH}/{video_id}", timeout=30, params={
            "fields": "likes.summary(true).limit(0),comments.summary(true).limit(0)", "access_token": token()}).json()
        if "likes" in j:
            out["likes"] = j["likes"].get("summary", {}).get("total_count", out.get("likes", 0))
        if "comments" in j:
            out["comments"] = j["comments"].get("summary", {}).get("total_count", out.get("comments", 0))
    except Exception:
        pass
    return out


def caption(info, yt_url=""):
    desc = info.get("description", "")
    parts = [info.get("title", "")]
    if info.get("end_question"):
        parts.append(f"👇 {info['end_question']} কমেন্টে লিখুন!")
    if info.get("next_tease"):
        parts.append(f"🔜 পরের পর্বে: {info['next_tease']} — ফলো করে রাখুন!")
    if yt_url:
        parts.append(f"▶️ YouTube-এ দেখুন: {yt_url}")
    parts.append(desc)
    return "\n\n".join(p for p in parts if p)


def publish(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    yt = {}
    if (d / "youtube.json").exists():
        yt = json.loads((d / "youtube.json").read_text(encoding="utf-8"))
    cap = caption(info, yt.get("url", ""))
    if info.get("kind") == "short" and (info.get("seconds") or 0) <= 90:
        res = post_reel(d / "video.mp4", cap)
    else:
        tag, repo = os.environ.get("RELEASE_TAG", ""), os.environ.get("GITHUB_REPOSITORY", "")
        vurl = f"https://github.com/{repo}/releases/download/{tag}/{tag}.mp4" if tag and repo else ""
        res = post_video(d / "video.mp4", info.get("title", ""), cap, video_url=vurl)
    time.sleep(15)
    try:
        st = status(res["video_id"])
        res["permalink"] = st.get("permalink_url", "")
        if res["permalink"] and not res["permalink"].startswith("http"):
            res["permalink"] = "https://www.facebook.com" + res["permalink"]
        res["fb_status"] = (st.get("status") or {}).get("video_status", "")
    except FBError:
        pass
    (d / "facebook.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    msg = f"### 📘 Facebook-এ পোস্ট হয়েছে ({res['page']})\nলিংক: {res.get('permalink') or res['url']}"
    print(msg)
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    return res


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] != "check":
            publish(sys.argv[1])
        else:
            p = page()
            print(f"✅ Facebook সংযোগ ঠিক — পেজ: {p.get('name')} (ID {p.get('id')}) · ফলোয়ার: {p.get('followers_count')}")
            print("   পেজের লিংক:", p.get("link"))
            vid = os.environ.get("FB_VIDEO_ID", "").strip()
            if vid:
                try:
                    print("   ভিডিও অবস্থা:", json.dumps(_ok(requests.get(f"{GRAPH}/{vid}", timeout=30, params={
                        "fields": "status,permalink_url,published,length", "access_token": token()}), "ভিডিও"), ensure_ascii=False))
                except FBError as e:
                    print("   ভিডিও অবস্থা দেখা গেল না:", e)
                print("   হিসাব:", json.dumps(video_stats(vid), ensure_ascii=False))
            try:
                dt = requests.get(f"{GRAPH}/debug_token", timeout=30, params={
                    "input_token": token(), "access_token": token()}).json().get("data", {})
                exp = dt.get("expires_at")
                print("✅ চাবির মেয়াদ: কখনো শেষ হবে না" if exp == 0 else f"⚠️ চাবির মেয়াদ শেষ হবে: {exp}")
                print("   অনুমতি:", ", ".join(dt.get("scopes", [])))
            except Exception as e:
                print("⚠️ মেয়াদ দেখা গেল না:", e)
    except FBError as e:
        print("❌", e)
        s = os.environ.get("GITHUB_STEP_SUMMARY")
        if s:
            with open(s, "a", encoding="utf-8") as f:
                f.write(f"### ❌ Facebook পোস্ট হয়নি\n{e}\n")
        sys.exit(1)
