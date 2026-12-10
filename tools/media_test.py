"""পরীক্ষা: অ্যাপ থেকে তোলা ছবি/ভিডিও (টুকরো জোড়া সহ) এজেন্ট ঠিকমতো পড়তে পারছে কি না।"""
from studio import media

cat = media.sync()
for it in cat.values():
    if it.get("gone") or not (it["name"].startswith(("IMG_2026121", "VID_2026121"))):
        continue
    print(f"- {it['name']} · {it['kind']} · {media.orientation(it)} · তারিখ {it.get('date')} · "
          f"{it.get('w')}x{it.get('h')} · সময় {it.get('dur', '-')} · টুকরো {len(it.get('parts') or [])}"
          f"{' · ব্যবহার হবে না: ' + str(it.get('bad')) if it.get('bad') else ''}")
