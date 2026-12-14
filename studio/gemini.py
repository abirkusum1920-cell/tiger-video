"""Gemini API — গবেষণা, স্ক্রিপ্ট আর তথ্য যাচাই।"""
import json
import re
import time

import requests

from . import config, quota

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(RuntimeError):
    pass


def _call(model, body, timeout=240):
    # নতুন "AQ." আর পুরোনো "AIza" দুই ধরনের চাবিই হেডারে পাঠানো হয়
    r = requests.post(API.format(model=model), headers={"x-goog-api-key": config.GEMINI_API_KEY},
                      json=body, timeout=timeout)
    quota.record(model, r.status_code, r.text[:2000] if r.status_code != 200 else "")
    if r.status_code != 200:
        raise GeminiError(f"{model}: HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    cands = data.get("candidates") or []
    if not cands:
        raise GeminiError(f"{model}: কোনো উত্তর আসেনি: {str(data)[:300]}")
    parts = cands[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts)
    return text, cands[0]


def generate(prompt, *, json_mode=False, search=False, temperature=0.8, retries=1, rounds=1):
    """মডেলের তালিকা ধরে চেষ্টা করে; একটায় সমস্যা হলে পরেরটা।
    ফেরত দেয় (text, sources)। sources = [(title, url), ...] (শুধু search=True হলে)।"""
    if not config.GEMINI_API_KEY:
        raise GeminiError("GEMINI_API_KEY সেট করা নেই")
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 16384},
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if search:
        body["tools"] = [{"google_search": {}}]
    last = None
    for rnd in range(rounds):
        if rnd:
            msg = str(last)
            if not ("HTTP 5" in msg or "HTTP 429" in msg or "timed out" in msg.lower()):
                break
            print(f"  [Gemini] সব মডেল ব্যস্ত — {60 * rnd} সেকেন্ড পরে আবার পুরো চেষ্টা ({rnd + 1}/{rounds})")
            time.sleep(60 * rnd)
        for model in config.GEMINI_MODELS:
            for attempt in range(retries + 1):
                try:
                    text, cand = _call(model, body)
                    sources = []
                    gm = cand.get("groundingMetadata") or {}
                    for ch in gm.get("groundingChunks", []) or []:
                        web = ch.get("web") or {}
                        if web.get("uri"):
                            sources.append((web.get("title", ""), web["uri"]))
                    print(f"  [Gemini] {model} ✓")
                    return text, sources
                except (GeminiError, requests.RequestException) as e:
                    last = e
                    print(f"  [Gemini] {model} চেষ্টা {attempt + 1} ব্যর্থ: {e}")
                    msg = str(e)
                    if "HTTP 5" in msg or ("HTTP 429" in msg and not search):
                        time.sleep(10 * (attempt + 1))
                        continue
                    break  # 404 বা খোঁজের সীমা শেষ হলে সরাসরি পরের মডেল
    raise GeminiError(f"সব মডেল ব্যর্থ: {last}")


def parse_json(text):
    """মডেলের লেখা থেকে JSON বের করে — সবসময় একটা dict ফেরত দেয়।
    (মডেল কখনো কখনো উত্তরটা [ {...} ] তালিকার ভেতরে মুড়ে দেয় — তখন ভেতরের dict নেওয়া হয়)"""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        out = json.loads(t, strict=False)  # লেখার ভেতরে নতুন-লাইন/ট্যাব থাকলেও চলবে
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise
        body = m.group(0)
        try:
            out = json.loads(body, strict=False)
        except json.JSONDecodeError:
            # শেষ চেষ্টা: অদৃশ্য নিয়ন্ত্রণ-অক্ষর আর শেষের বাড়তি কমা সরিয়ে
            body = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", body)
            body = re.sub(r",\s*([}\]])", r"\1", body)
            out = json.loads(body, strict=False)
    if isinstance(out, list):
        out = next((x for x in out if isinstance(x, dict)), {})
    if not isinstance(out, dict):
        out = {}
    return out
