"""একটা ভিডিও প্রাইভেট/আনপাবলিশ করা (YouTube ও Facebook)। শুধু হাতে চালানো হয়।"""
import os
import sys

import requests

from studio import facebook, youtube

yt_id, fb_id = sys.argv[1], sys.argv[2]
if yt_id and yt_id != "-":
    r = requests.put(f"{youtube.API}/videos", params={"part": "status"}, timeout=60,
                     headers={"Authorization": f"Bearer {youtube.access_token()}"},
                     json={"id": yt_id, "status": {"privacyStatus": "private"}})
    print("YouTube", yt_id, "->", r.status_code, "private" if r.ok else r.text[:300])
if fb_id and fb_id != "-":
    r = requests.post(f"{facebook.GRAPH}/{fb_id}", timeout=60,
                      data={"published": "false", "access_token": facebook.token()})
    print("Facebook", fb_id, "->", r.status_code, r.text[:300])
