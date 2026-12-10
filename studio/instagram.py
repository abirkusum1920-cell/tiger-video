"""Instagram (TIGER ট্রাস্ট) — Shorts গুলো Reel হিসেবে পোস্ট।

গোপন চাবি: FB_PAGE_TOKEN (TIGER ট্রাস্টের Facebook পেজের চাবি; Instagram ওই পেজের সাথে জোড়া)
পদ্ধতি: Instagram API with Facebook Login — resumable upload (ভিডিও সরাসরি পাঠানো হয়, কোনো
পাবলিক লিংক লাগে না)। বড় (আড়াআড়ি) ভিডিও Instagram-এ পাঠানো হয় না — শুধু Shorts।
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

VER = "v21.0"
GRAPH = f"https://graph.facebook.com/{VER}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{VER}"


class IGError(RuntimeError):
    pass


def token():
    t = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not t:
        raise IGError("GitHub secret FB_PAGE_TOKEN নেই")
    return t


def _ok(r, what):
    try:
        j = r.json()
    except Exception:
        j = {"raw": r.text[:300]}
    if r.status_code >= 300 or (isinstance(j, dict) and j.get("error")):
        err = j.get("error", {}) if isinstance(j, dict) else {}
        msg = err.get("error_user_msg") or err.get("message") or str(j)[:300]
        raise IGError(f"{what} ব্যর্থ ({r.status_code}): {msg}")
    return j


_IG = {}


def account():
    """পেজের সাথে জোড়া Instagram অ্যাকাউন্ট: id, username, followers_count, media_count"""
    if _IG:
        return _IG
    j = _ok(requests.get(f"{GRAPH}/me", timeout=30, params={
        "fields": "id,name,instagram_business_account{id,username,followers_count,media_count}",
        "access_token": token()}), "Instagram অ্যাকাউন্ট খোঁজা")
    from studio.facebook import PAGE_ID
    if (PAGE_ID and str(j.get("id")) != PAGE_ID) or (not PAGE_ID and "tiger" not in str(j.get("name", "")).lower()):
        raise IGError(f"ভুল পেজের চাবি বসানো আছে — এটা \"{j.get('name')}\" পেজের চাবি, TIGER ট্রাস্টের নয়। "
                      "কিছু পোস্ট করা হয়নি।")
    ig = j.get("instagram_business_account")
    if not ig:
        raise IGError("পেজের সাথে কোনো Instagram Professional অ্যাকাউন্ট জোড়া পাওয়া যায়নি "
                      "(অথবা চাবিতে instagram_basic অনুমতি নেই)")
    _IG.update(ig)
    return _IG


def caption(info, yt_url=""):
    """Instagram-এর নিয়ম: ২২০০ অক্ষর, সর্বোচ্চ ৩০ হ্যাশট্যাগ, লিংক চাপা যায় না।"""
    desc = info.get("description", "")
    main = desc.split("📚 তথ্যসূত্র")[0]
    tags = re.findall(r"#[\wঀ-৿]+", desc)
    main = re.sub(r"#[\wঀ-৿]+", "", main)
    main = "\n".join(l.rstrip() for l in main.splitlines() if "http" not in l).strip()
    disclosure = next((l.strip() for l in desc.splitlines() if l.strip().startswith("ℹ️")), "")
    for t in info.get("tags", []):
        t = "#" + re.sub(r"[^\wঀ-৿]", "", str(t))
        if len(t) > 2:
            tags.append(t)
    seen, hashtags = set(), []
    for t in ["#সিউড়ি", "#বীরভূম", "#দান", "#মানবসেবা"] + [x for x in tags if x.lower() != "#shorts"]:
        if t.lower() not in seen:
            seen.add(t.lower())
            hashtags.append(t)
    hashtags = hashtags[:25]
    parts = [info.get("title", ""), main[:1300]]
    if info.get("end_question"):
        parts.append(f"👇 {info['end_question']} কমেন্টে লিখুন!")
    if info.get("next_tease"):
        parts.append(f"🔜 পরের পর্বে: {info['next_tease']}")
    parts.append("🔔 প্রতি শুক্রবারের খবর পেতে ফলো করুন। 🙏 দান করতে ফোন / PhonePe: 9832899309")
    if disclosure:
        parts.append(disclosure)
    parts.append(" ".join(hashtags))
    cap = "\n\n".join(p for p in parts if p)
    return cap[:2200]


def container_status(cid):
    return _ok(requests.get(f"{GRAPH}/{cid}", timeout=30, params={
        "fields": "status_code,status", "access_token": token()}), "অবস্থা দেখা")


def _wait(cid):
    """Instagram ভিডিও প্রসেস করা পর্যন্ত অপেক্ষা (সর্বোচ্চ ~১০ মিনিট)"""
    for _ in range(40):
        time.sleep(15)
        st = container_status(cid)
        code = st.get("status_code")
        print("   Instagram প্রসেসিং:", code)
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise IGError(f"Instagram ভিডিওটা নিতে পারেনি ({code}): {st.get('status', '')}")
    raise IGError("Instagram-এ প্রসেসিং ১০ মিনিটেও শেষ হয়নি")


def _container_upload(ig, video_path, cap, thumb_ms):
    """পদ্ধতি ১: ভিডিও সরাসরি Meta-র সার্ভারে পাঠানো (resumable upload)"""
    c = _ok(requests.post(f"{GRAPH}/{ig['id']}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": cap,
        "share_to_feed": "true", "thumb_offset": str(thumb_ms), "access_token": token()}), "Reel তৈরি শুরু")
    cid = c["id"]
    uri = c.get("uri") or f"{RUPLOAD}/{cid}"
    size = Path(video_path).stat().st_size
    with open(video_path, "rb") as f:
        _ok(requests.post(uri, data=f, timeout=900, headers={
            "Authorization": f"OAuth {token()}", "offset": "0", "file_size": str(size),
            "Content-Type": "application/octet-stream"}), "Reel আপলোড")
    _wait(cid)
    return cid


def _container_url(ig, video_url, cap, thumb_ms):
    """পদ্ধতি ২: Instagram নিজে পাবলিক লিংক (GitHub Release) থেকে ভিডিও নিয়ে যায়"""
    c = _ok(requests.post(f"{GRAPH}/{ig['id']}/media", timeout=60, data={
        "media_type": "REELS", "video_url": video_url, "caption": cap,
        "share_to_feed": "true", "thumb_offset": str(thumb_ms), "access_token": token()}), "Reel তৈরি (লিংক থেকে)")
    _wait(c["id"])
    return c["id"]


def post_reel(video_path, cap, thumb_ms=2000, video_url=""):
    ig = account()
    # পাবলিক লিংক থাকলে সেটাই আগে (পরীক্ষায় এটা কাজ করেছে); না হলে সরাসরি আপলোড
    if video_url:
        try:
            cid = _container_url(ig, video_url, cap, thumb_ms)
        except IGError as e:
            print(f"⚠️ লিংক থেকে হয়নি ({e}) — এবার সরাসরি আপলোড করে দেখছি")
            cid = _container_upload(ig, video_path, cap, thumb_ms)
    else:
        cid = _container_upload(ig, video_path, cap, thumb_ms)
    pub = _ok(requests.post(f"{GRAPH}/{ig['id']}/media_publish", timeout=60, data={
        "creation_id": cid, "access_token": token()}), "Reel প্রকাশ")
    mid = pub["id"]
    link = ""
    try:
        link = _ok(requests.get(f"{GRAPH}/{mid}", timeout=30, params={
            "fields": "permalink", "access_token": token()}), "লিংক").get("permalink", "")
    except IGError:
        pass
    return {"media_id": mid, "username": ig.get("username", ""),
            "url": link or f"https://www.instagram.com/{ig.get('username', '')}/"}


INSIGHT_METRICS = "views,reach,likes,comments,shares,saved"


def media_stats(media_id):
    """একটা Reel-এর হিসাব: views, reach, likes, comments, shares, saved (যা পাওয়া যায়)।"""
    out = {}
    try:
        j = requests.get(f"{GRAPH}/{media_id}/insights", timeout=30, params={
            "metric": INSIGHT_METRICS, "access_token": token()}).json()
        if j.get("error"):
            out["_err"] = j["error"].get("message", "")[:120]
        for m in j.get("data", []):
            v = (m.get("values") or [{}])[0].get("value")
            if v is None:
                v = (m.get("total_value") or {}).get("value")
            if isinstance(v, (int, float)):
                out[m["name"]] = int(v)
    except Exception as e:
        out["_err"] = str(e)[:120]
    try:
        j = requests.get(f"{GRAPH}/{media_id}", timeout=30, params={
            "fields": "like_count,comments_count", "access_token": token()}).json()
        out.setdefault("likes", j.get("like_count", 0))
        out.setdefault("comments", j.get("comments_count", 0))
    except Exception:
        pass
    return out


def online_hours(days=7):
    """ফলোয়াররা দিনের কোন ঘণ্টায় বেশি অনলাইন থাকেন — ভারতীয় সময়ে {ঘণ্টা: গড় সংখ্যা}।
    Instagram এটা দেয় শুধু ১০০+ ফলোয়ার হলে; না হলে খালি {} ফেরত।
    Instagram-এর 'দিন' শুরু হয় ক্যালিফোর্নিয়ার মাঝরাত থেকে, তাই end_time দেখে ঘণ্টা মিলিয়ে নেওয়া হয়।"""
    from datetime import datetime, timedelta, timezone
    ig = account()
    until = datetime.now(timezone.utc)
    since = until - timedelta(days=days)
    j = requests.get(f"{GRAPH}/{ig['id']}/insights", timeout=30, params={
        "metric": "online_followers", "period": "lifetime",
        "since": int(since.timestamp()), "until": int(until.timestamp()), "access_token": token()}).json()
    tot, cnt = {}, {}
    for m in j.get("data", []):
        for v in m.get("values", []):
            val, end = v.get("value"), v.get("end_time", "")
            if not isinstance(val, dict) or not val or not end:
                continue
            start_utc = datetime.strptime(end[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc) - timedelta(days=1)
            for h, n in val.items():
                ist = (start_utc + timedelta(hours=int(h), minutes=330)).hour
                tot[ist] = tot.get(ist, 0) + (n or 0)
                cnt[ist] = cnt.get(ist, 0) + 1
    return {h: tot[h] / cnt[h] for h in tot if cnt[h]}


def publish(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    if info.get("kind") != "short" or (info.get("seconds") or 0) > 180:
        res = {"skipped": "বড় ভিডিও Instagram-এ পাঠানো হয় না (শুধু Shorts)"}
        (d / "instagram.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        print("ℹ️", res["skipped"])
        return res
    yt = {}
    if (d / "youtube.json").exists():
        yt = json.loads((d / "youtube.json").read_text(encoding="utf-8"))
    tag, repo = os.environ.get("RELEASE_TAG", ""), os.environ.get("GITHUB_REPOSITORY", "")
    vurl = f"https://github.com/{repo}/releases/download/{tag}/{tag}.mp4" if tag and repo else ""
    res = post_reel(d / "video.mp4", caption(info, yt.get("url", "")), video_url=vurl)
    (d / "instagram.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    msg = f"### 📸 Instagram-এ পোস্ট হয়েছে (@{res['username']})\nলিংক: {res['url']}"
    print(msg)
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    return res


def check():
    ig = account()
    print(f"✅ Instagram সংযোগ ঠিক — @{ig.get('username')} (ID {ig.get('id')}) · "
          f"ফলোয়ার: {ig.get('followers_count')} · পোস্ট: {ig.get('media_count')}")
    try:
        lim = requests.get(f"{GRAPH}/{ig['id']}/content_publishing_limit", timeout=30, params={
            "fields": "quota_usage,config", "access_token": token()}).json()
        d = (lim.get("data") or [{}])[0]
        print(f"   আজকের পোস্ট-সীমা: {d.get('quota_usage', '?')} / {(d.get('config') or {}).get('quota_total', '?')}")
    except Exception as e:
        print("   পোস্ট-সীমা দেখা গেল না:", e)
    try:
        dt = requests.get(f"{GRAPH}/debug_token", timeout=30, params={
            "input_token": token(), "access_token": token()}).json().get("data", {})
        scopes = dt.get("scopes", [])
        need = ["instagram_basic", "instagram_content_publish", "instagram_manage_insights",
                "instagram_manage_comments", "pages_manage_posts", "read_insights"]
        miss = [s for s in need if s not in scopes]
        print("✅ চাবির মেয়াদ: কখনো শেষ হবে না" if dt.get("expires_at") == 0
              else f"⚠️ চাবির মেয়াদ শেষ হবে: {dt.get('expires_at')}")
        print("   অনুমতি:", ", ".join(scopes))
        print("✅ দরকারি সব অনুমতি আছে" if not miss else "⚠️ এই অনুমতিগুলো নেই: " + ", ".join(miss))
    except Exception as e:
        print("⚠️ মেয়াদ দেখা গেল না:", e)
    try:
        j = requests.get(f"{GRAPH}/{ig['id']}/media", timeout=30, params={
            "fields": "id,permalink,timestamp", "limit": 5, "access_token": token()}).json()
        for m in j.get("data", []):
            print(f"   সাম্প্রতিক পোস্ট: {m.get('id')} {m.get('permalink')} {m.get('timestamp')}")
    except Exception:
        pass
    mid = os.environ.get("IG_MEDIA_ID", "").strip()
    if mid:
        print("   হিসাব:", json.dumps(media_stats(mid), ensure_ascii=False))


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] != "check":
            publish(sys.argv[1])
        else:
            check()
    except IGError as e:
        print("❌", e)
        s = os.environ.get("GITHUB_STEP_SUMMARY")
        if s:
            with open(s, "a", encoding="utf-8") as f:
                f.write(f"### ❌ Instagram-এ পোস্ট হয়নি\n{e}\n")
        sys.exit(1)
