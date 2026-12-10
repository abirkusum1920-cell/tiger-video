"""YouTube সংযোগ: চ্যানেল যাচাই, ভিডিও আপলোড (Private), থাম্বনেইল, কমেন্ট, অ্যানালিটিক্স।

গোপন চাবি (GitHub secrets): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
_token = {"value": None, "exp": 0}


class YTError(RuntimeError):
    pass


def access_token():
    if _token["value"] and time.time() < _token["exp"] - 60:
        return _token["value"]
    need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
    missing = [k for k in need if not os.environ.get(k, "").strip()]
    if missing:
        raise YTError("GitHub secret নেই: " + ", ".join(missing))
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"].strip(),
        "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(),
        "grant_type": "refresh_token"}, timeout=30)
    if r.status_code != 200:
        raise YTError(f"টোকেন পাওয়া যায়নি ({r.status_code}): {r.text[:300]}")
    j = r.json()
    _token["value"], _token["exp"] = j["access_token"], time.time() + int(j.get("expires_in", 3600))
    return _token["value"]


def _h(extra=None):
    h = {"Authorization": f"Bearer {access_token()}"}
    h.update(extra or {})
    return h


def _check(r, what):
    if r.status_code >= 300:
        raise YTError(f"{what} ব্যর্থ ({r.status_code}): {r.text[:500]}")
    return r.json() if r.text.strip() else {}


def my_channel():
    j = _check(requests.get(f"{API}/channels", headers=_h(), timeout=30, params={
        "part": "snippet,statistics,status", "mine": "true"}), "চ্যানেল তথ্য")
    items = j.get("items") or []
    if not items:
        raise YTError("এই চাবির সাথে কোনো চ্যানেল যুক্ত নেই")
    c = items[0]
    return {"id": c["id"], "title": c["snippet"]["title"],
            "handle": c["snippet"].get("customUrl", ""),
            "subscribers": c["statistics"].get("subscriberCount"),
            "views": c["statistics"].get("viewCount"),
            "videos": c["statistics"].get("videoCount")}


def upload(video_path, title, description, tags, *, privacy="private", ai_synthetic=False,
           publish_at=None, category_id="29"):
    """ভিডিও আপলোড।"""
    title = title.strip()[:100]
    description = description[:4900]
    tags_ok, total = [], 0
    for t in tags:
        t = str(t).strip().lstrip("#")
        if t and total + len(t) + 2 < 480:
            tags_ok.append(t)
            total += len(t) + 2
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": bool(ai_synthetic), "embeddable": True}
    if publish_at:
        status.update({"privacyStatus": "private", "publishAt": publish_at})
    body = {"snippet": {"title": title, "description": description, "tags": tags_ok,
                        "categoryId": category_id, "defaultLanguage": "bn",
                        "defaultAudioLanguage": "bn"},
            "status": status}
    size = Path(video_path).stat().st_size
    r = requests.post(f"{UPLOAD}/videos", timeout=60,
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers=_h({"Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Type": "video/mp4",
                                  "X-Upload-Content-Length": str(size)}),
                      data=json.dumps(body, ensure_ascii=False).encode("utf-8"))
    if r.status_code != 200:
        raise YTError(f"আপলোড শুরু হয়নি ({r.status_code}): {r.text[:500]}")
    url = r.headers["Location"]
    for attempt in range(4):
        with open(video_path, "rb") as f:
            r = requests.put(url, data=f, timeout=900,
                             headers=_h({"Content-Type": "video/mp4", "Content-Length": str(size)}))
        if r.status_code in (200, 201):
            v = r.json()
            return {"id": v["id"], "url": f"https://youtu.be/{v['id']}",
                    "privacy": v.get("status", {}).get("privacyStatus"),
                    "upload_status": v.get("status", {}).get("uploadStatus")}
        if r.status_code < 500:
            raise YTError(f"আপলোড ব্যর্থ ({r.status_code}): {r.text[:500]}")
        time.sleep(10 * (attempt + 1))
    raise YTError("আপলোড বারবার ব্যর্থ (সার্ভার সমস্যা)")


def set_thumbnail(video_id, jpg_path):
    with open(jpg_path, "rb") as f:
        r = requests.post(f"{UPLOAD}/thumbnails/set", params={"videoId": video_id}, timeout=120,
                          headers=_h({"Content-Type": "image/jpeg"}), data=f.read())
    return _check(r, "থাম্বনেইল")


def video_status(video_id):
    j = _check(requests.get(f"{API}/videos", headers=_h(), timeout=30, params={
        "part": "status,statistics,snippet", "id": video_id}), "ভিডিও অবস্থা")
    return (j.get("items") or [None])[0]


def series_playlist(series):
    """সিরিজের Playlist খুঁজে দেয়, না থাকলে তৈরি করে। ফেরত: playlist id।"""
    import json as _j
    sp = Path("state/playlists.json")
    try:
        known = _j.loads(sp.read_text(encoding="utf-8"))
    except Exception:
        known = {}
    if known.get(series):
        return known[series]
    title = f"{series} | TIGER ট্রাস্ট"
    j = _check(requests.get(f"{API}/playlists", headers=_h(), timeout=30, params={
        "part": "snippet", "mine": "true", "maxResults": 50}), "Playlist তালিকা")
    pid = next((p["id"] for p in j.get("items", []) if p["snippet"]["title"] == title), None)
    if not pid:
        j = _check(requests.post(f"{API}/playlists", params={"part": "snippet,status"}, timeout=30,
                                 headers=_h({"Content-Type": "application/json"}),
                                 json={"snippet": {"title": title, "defaultLanguage": "bn",
                                                   "description": f"T.I.G.E.R The Charitable Trust, সিউড়ি — \"{series}\""},
                                       "status": {"privacyStatus": "public"}}), "Playlist তৈরি")
        pid = j["id"]
    known[series] = pid
    sp.parent.mkdir(exist_ok=True)
    sp.write_text(_j.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    return pid


def add_to_playlist(playlist_id, video_id, tries=4):
    """নতুন তৈরি Playlist-এ সঙ্গে সঙ্গে যোগ করতে গেলে YouTube কখনো 409 দেয় — একটু থেমে আবার চেষ্টা।"""
    import time as _t
    for i in range(tries):
        r = requests.post(f"{API}/playlistItems", params={"part": "snippet"}, timeout=30,
                          headers=_h({"Content-Type": "application/json"}),
                          json={"snippet": {"playlistId": playlist_id,
                                            "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
        if r.status_code in (409, 500, 503) and i < tries - 1:
            _t.sleep(20 * (i + 1))
            continue
        return _check(r, "Playlist-এ যোগ")


def playlist_video_ids(playlist_id):
    j = _check(requests.get(f"{API}/playlistItems", headers=_h(), timeout=30, params={
        "part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}), "Playlist পড়া")
    return {i["contentDetails"]["videoId"] for i in j.get("items", [])}


def comment_threads(channel_id, max_results=50):
    j = _check(requests.get(f"{API}/commentThreads", headers=_h(), timeout=30, params={
        "part": "snippet,replies", "allThreadsRelatedToChannelId": channel_id,
        "maxResults": max_results, "order": "time", "textFormat": "plainText"}), "কমেন্ট পড়া")
    return j.get("items", [])


def reply(parent_id, text):
    return _check(requests.post(f"{API}/comments", params={"part": "snippet"}, timeout=30,
                                headers=_h({"Content-Type": "application/json"}),
                                json={"snippet": {"parentId": parent_id, "textOriginal": text}}),
                  "কমেন্টের উত্তর")


def post_comment(video_id, text):
    return _check(requests.post(f"{API}/commentThreads", params={"part": "snippet"}, timeout=30,
                                headers=_h({"Content-Type": "application/json"}),
                                json={"snippet": {"videoId": video_id, "topLevelComment": {
                                    "snippet": {"textOriginal": text}}}}), "কমেন্ট পোস্ট")


def analytics(start, end, metrics="views,estimatedMinutesWatched,averageViewDuration,subscribersGained,likes,comments",
              dimensions=None, sort=None, max_results=None):
    p = {"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": metrics}
    if dimensions:
        p["dimensions"] = dimensions
    if sort:
        p["sort"] = sort
    if max_results:
        p["maxResults"] = max_results
    return _check(requests.get(ANALYTICS, headers=_h(), params=p, timeout=30), "অ্যানালিটিক্স")


if __name__ == "__main__":
    # যাচাই: শুধু পড়ে দেখে, কিছু আপলোড বা বদল করে না
    try:
        c = my_channel()
        print(f"✅ সংযোগ ঠিক আছে — চ্যানেল: {c['title']} ({c['handle']})  ID: {c['id']}")
        print(f"   সাবস্ক্রাইবার: {c['subscribers']} | ভিউ: {c['views']} | ভিডিও: {c['videos']}")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"### ✅ YouTube সংযোগ ঠিক আছে\nচ্যানেল: **{c['title']}** ({c['handle']})\n\n"
                        f"সাবস্ক্রাইবার: {c['subscribers']} · ভিউ: {c['views']} · ভিডিও: {c['videos']}\n")
        vid = os.environ.get("VIDEO_ID", "").strip()
        if vid:
            v = video_status(vid) or {}
            st = v.get("status", {})
            print(f"🎬 ভিডিও {vid}: privacy={st.get('privacyStatus')} upload={st.get('uploadStatus')} "
                  f"ভিউ={v.get('statistics', {}).get('viewCount')}")
        try:
            from datetime import date, timedelta
            a = analytics((date.today() - timedelta(days=7)).isoformat(), date.today().isoformat())
            print("✅ অ্যানালিটিক্স পড়া যাচ্ছে:", a.get("rows"))
        except YTError as e:
            print("⚠️ অ্যানালিটিক্স:", e)
    except YTError as e:
        print("❌", e)
        sys.exit(1)
