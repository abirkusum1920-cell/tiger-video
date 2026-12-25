"""এডিটিং — নিজের তোলা ছবি/ভিডিও (তোলার তারিখসহ), দাতাদের নামের পর্দা, শেষের নম্বর আর লোগো, কণ্ঠ আর মিউজিক জুড়ে MP4।

পর্দায় লেখা থাকে শুধু: ছবির তারিখ (পাওয়া গেলে), দাতাদের নাম (ছবি কম পড়লে), শেষে ফোন নম্বর আর লোগো।
"""
import os
import re
import subprocess
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, features

from . import config

WHITE = (255, 255, 255)
CREAM = (243, 234, 214)
INK = (43, 29, 20)
GREEN = (15, 61, 42)
MAROON = (122, 29, 46)
GOLD = (176, 141, 60)


def run(cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg ব্যর্থ:\n" + " ".join(map(str, cmd))[:600] + "\n" + p.stderr[-1500:])
    return p


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


# ---------- লেখা ----------

@lru_cache(None)
def font_path(bold=True):
    for name in (["Noto Sans Bengali:bold", "Noto Sans Bengali UI:bold"] if bold else
                 ["Noto Sans Bengali", "Noto Sans Bengali UI"]):
        try:
            f = subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
            if f and "Bengali" in f:
                return f
        except FileNotFoundError:
            pass
    for f in ["/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"]:
        if os.path.exists(f):
            return f
    raise RuntimeError("বাংলা ফন্ট পাওয়া যায়নি")


@lru_cache(None)
def latin_font_path(bold=True):
    for name in (["Noto Sans:bold", "DejaVu Sans:bold"] if bold else ["Noto Sans", "DejaVu Sans"]):
        try:
            f = subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
            if f and os.path.exists(f) and "Bengali" not in f:
                return f
        except FileNotFoundError:
            pass
    return font_path(bold)


EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


def clean(text):
    return re.sub(r"\s+", " ", EMOJI_RE.sub("", text or "")).strip()


def is_bn(ch):
    o = ord(ch)
    return 0x0980 <= o <= 0x09FF or o in (0x0964, 0x0965, 0x200c, 0x200d)


def runs(text):
    out = []
    for ch in text:
        if ch in " ,.!?;:-'\"()/" and out:
            out[-1][0] += ch
            continue
        b = is_bn(ch)
        if out and out[-1][1] == b:
            out[-1][0] += ch
        else:
            out.append([ch, b])
    return [(t, b) for t, b in out]


@lru_cache(None)
def font(size, bold=True):
    kw = {"layout_engine": ImageFont.Layout.RAQM} if features.check("raqm") else {}
    return ImageFont.truetype(font_path(bold), size, **kw)


@lru_cache(None)
def font_latin(size, bold=True):
    return ImageFont.truetype(latin_font_path(bold), size)


def mixed_len(d, text, fnt):
    lf = font_latin(fnt.size)
    return sum(d.textlength(t, font=fnt if b else lf) for t, b in runs(text))


def draw_mixed(d, xy, text, fnt, fill, stroke=0, align="center", stroke_fill=(0, 0, 0)):
    lf = font_latin(fnt.size)
    x, y = xy
    if align == "center":
        x -= mixed_len(d, text, fnt) / 2
    base = y + fnt.getmetrics()[0]
    for t, b in runs(text):
        f = fnt if b else lf
        d.text((x, base), t, font=f, fill=fill, anchor="ls", stroke_width=stroke, stroke_fill=stroke_fill)
        x += d.textlength(t, font=f)


def wrap(d, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if mixed_len(d, t, fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def soft_text(img, lines_xy, fnt, fill, align="center"):
    """বাক্স ছাড়া লেখা, পেছনে নরম ছায়া — যেকোনো ছবিতে পড়া যায়।"""
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    r = max(2, fnt.size // 9)
    for (x, y), t in lines_xy:
        draw_mixed(sd, (x, y), t, fnt, (0, 0, 0, 255), r, align=align)
    sh = sh.filter(ImageFilter.GaussianBlur(max(3, fnt.size // 7)))
    img.alpha_composite(sh)
    img.alpha_composite(sh)
    d = ImageDraw.Draw(img)
    for (x, y), t in lines_xy:
        draw_mixed(d, (x, y), t, fnt, fill, 0, align=align)


def check_text_engine():
    ok = features.check("raqm")
    print(f"  [লেখা] বাংলা যুক্তাক্ষর ইঞ্জিন (raqm): {'চালু ✓' if ok else 'নেই ✗'} · ফন্ট: {font_path(True)}")
    return ok


@lru_cache(None)
def logo(size, round_=True):
    im = Image.open(config.ASSETS / "logo.png").convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    if round_:
        md.rounded_rectangle([0, 0, size - 1, size - 1], radius=size // 6, fill=255)
    else:
        md.rectangle([0, 0, size, size], fill=255)
    im.putalpha(mask)
    return im


# ---------- পর্দার ছবি (PNG) ----------

def date_png(path, kind, text):
    """ছবি তোলার তারিখ — ওপরে বাঁদিকে, ছোট, বাক্স ছাড়া (YouTube/Facebook-এর বোতাম এড়িয়ে)।"""
    f = config.FORMATS[kind]
    img = Image.new("RGBA", (f["w"], f["h"]), (0, 0, 0, 0))
    if kind == "short":
        soft_text(img, [((60, 236), clean(text))], font(44), WHITE, align="left")
    else:
        soft_text(img, [((56, 44), clean(text))], font(40), WHITE, align="left")
    img.save(path)
    return path


def name_badge(path, kind, name, photo=None):
    """বড় ভিডিওতে কাজের ছবির ওপর ভেসে থাকা ছোট কার্ড — নিচে বাঁদিকে দাতার নাম (বড়) আর ছবি থাকলে গোল ফ্রেমে।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    name = clean(name)
    ph = None
    if photo:
        try:
            with Image.open(photo) as im0:
                ph = ImageOps.exif_transpose(im0).convert("RGB")
        except Exception:
            ph = None
    side = 190 if ph else 0
    fnt, lines = fit_text(d, name, 760, 84, 48, 2)
    lh = int(fnt.size * 1.2)
    tw = max(mixed_len(d, l, fnt) for l in lines)
    pad = 34
    bw = pad + (side + 34 if ph else 0) + tw + pad + 10
    bh = max(side + 2 * pad, lh * len(lines) + 2 * pad + 10)
    x0, y0 = 70, h - bh - 90
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([x0 + 8, y0 + 10, x0 + bw + 8, y0 + bh + 10], 34, fill=(0, 0, 0, 90))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], 34, fill=(255, 250, 238, 242), outline=GOLD + (255,), width=5)
    tx = x0 + pad
    if ph:
        ph = ImageOps.fit(ph, (side, side), Image.LANCZOS, centering=(0.5, 0.35))
        mask = Image.new("L", (side, side), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, side - 1, side - 1], fill=255)
        py = y0 + (bh - side) // 2
        d.ellipse([tx - 7, py - 7, tx + side + 6, py + side + 6], fill=GOLD + (255,))
        img.paste(ph, (tx, py), mask)
        tx += side + 34
    y = y0 + (bh - lh * len(lines)) / 2
    for l in lines:
        draw_mixed(d, (tx, y), l, fnt, GREEN, align="left")
        y += lh
    img.save(path)
    return path


def merge_overlays(paths, out):
    """একাধিক স্বচ্ছ PNG (তারিখ, নামের কার্ড) একটাতে"""
    paths = [p for p in paths if p]
    if not paths:
        return None
    if len(paths) == 1:
        return paths[0]
    with Image.open(paths[0]) as a:
        base = a.convert("RGBA")
    for p in paths[1:]:
        with Image.open(p) as b:
            base.alpha_composite(b.convert("RGBA"))
    base.save(out)
    return out


def cream_bg(w, h):
    bg = Image.new("RGBA", (w, h), CREAM + (255,))
    d = ImageDraw.Draw(bg)
    # হালকা ভিনেট আর সোনালি ফ্রেম
    inset = int(min(w, h) * 0.04)
    d.rectangle([inset, inset, w - inset, h - inset], outline=GOLD + (255,), width=max(3, w // 360))
    return bg


def fit_text(d, text, max_w, start, minimum, max_lines):
    size = start
    while True:
        fnt = font(size)
        lines = wrap(d, text, fnt, max_w)
        if (len(lines) <= max_lines and all(mixed_len(d, l, fnt) <= max_w for l in lines)) or size <= minimum:
            return fnt, lines
        size -= 6


def donor_card(path, kind, name, line=""):
    """দাতার নাম — বড়, মোটা, স্পষ্ট। line থাকলে নিচে ছোট লাইন।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = cream_bg(w, h)
    d = ImageDraw.Draw(img)
    name = clean(name)
    if kind == "short":
        fnt, lines = fit_text(d, name, w - 180, 156, 70, 3)
        cy = 860
    else:
        fnt, lines = fit_text(d, name, w - 360, 160, 70, 2)
        cy = 470 if line else 520
    lh = int(fnt.size * 1.25)
    y = cy - lh * len(lines) / 2
    for l in lines:
        draw_mixed(d, (w / 2, y), l, fnt, GREEN)
        y += lh
    if line:
        lf, llines = fit_text(d, clean(line), w - (220 if kind == "short" else 420), 64 if kind == "short" else 58, 40, 3)
        y += int(lf.size * 0.7)
        for l in llines:
            draw_mixed(d, (w / 2, y), l, lf, MAROON)
            y += int(lf.size * 1.3)
    img.convert("RGB").save(path, quality=95)
    return path


def donor_feature_card(path, kind, name, amount_text="", photo=None):
    """দাতা সম্মান: ছবি (থাকলে), নাম বড় ও মোটা, নিচে দানের অঙ্ক।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = cream_bg(w, h)
    d = ImageDraw.Draw(img)
    name = clean(name)
    ph = None
    if photo:
        try:
            with Image.open(photo) as im0:
                ph = ImageOps.exif_transpose(im0).convert("RGB")
        except Exception:
            ph = None
    if kind == "short":
        y_name = 980 if ph else 820
        if ph:
            side = 560
            ph = ImageOps.fit(ph, (side, side), Image.LANCZOS, centering=(0.5, 0.35))
            mask = Image.new("L", (side, side), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, side - 1, side - 1], fill=255)
            ring = Image.new("RGBA", (side + 24, side + 24), (0, 0, 0, 0))
            ImageDraw.Draw(ring).ellipse([0, 0, side + 23, side + 23], fill=GOLD + (255,))
            img.alpha_composite(ring, ((w - side - 24) // 2, 368))
            img.paste(ph, ((w - side) // 2, 380), mask)
        fnt, lines = fit_text(d, name, w - 180, 150, 70, 3)
        cx, max_amt = w / 2, w - 220
        lh = int(fnt.size * 1.22)
        y = y_name
        for l in lines:
            draw_mixed(d, (cx, y), l, fnt, GREEN)
            y += lh
        if amount_text:
            af, al = fit_text(d, clean(amount_text), max_amt, 90, 44, 2)
            y += int(af.size * 0.5)
            for l in al:
                draw_mixed(d, (cx, y), l, af, MAROON)
                y += int(af.size * 1.3)
    else:
        if ph:
            side = 560
            ph = ImageOps.fit(ph, (side, side), Image.LANCZOS, centering=(0.5, 0.35))
            mask = Image.new("L", (side, side), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, side - 1, side - 1], fill=255)
            ring = Image.new("RGBA", (side + 24, side + 24), (0, 0, 0, 0))
            ImageDraw.Draw(ring).ellipse([0, 0, side + 23, side + 23], fill=GOLD + (255,))
            img.alpha_composite(ring, (168, (h - side - 24) // 2))
            img.paste(ph, (180, (h - side) // 2), mask)
            cx, max_w = 180 + side + (w - 180 - side) / 2, w - side - 420
        else:
            cx, max_w = w / 2, w - 360
        fnt, lines = fit_text(d, name, max_w, 140, 64, 2)
        lh = int(fnt.size * 1.22)
        af, al = (fit_text(d, clean(amount_text), max_w, 70, 40, 2) if amount_text else (None, []))
        block = lh * len(lines) + (int(af.size * 1.3) * len(al) + int(af.size * 0.5) if af else 0)
        y = (h - block) / 2
        for l in lines:
            draw_mixed(d, (cx, y), l, fnt, GREEN)
            y += lh
        if af:
            y += int(af.size * 0.5)
            for l in al:
                draw_mixed(d, (cx, y), l, af, MAROON)
                y += int(af.size * 1.3)
    img.convert("RGB").save(path, quality=95)
    return path


def line_card(path, kind, text):
    """সব দাতার নামের পরে একটাই লাইন।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = cream_bg(w, h)
    d = ImageDraw.Draw(img)
    fnt, lines = fit_text(d, clean(text), w - (200 if kind == "short" else 380), 96 if kind == "short" else 90, 50, 5)
    lh = int(fnt.size * 1.3)
    y = (860 if kind == "short" else 540) - lh * len(lines) / 2
    for l in lines:
        draw_mixed(d, (w / 2, y), l, fnt, MAROON)
        y += lh
    img.convert("RGB").save(path, quality=95)
    return path


def end_card(path, kind, with_logo):
    """শেষের পর্দা: ফোন নম্বর (লেখায়), শেষ কয়েক সেকেন্ড লোগো।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = cream_bg(w, h)
    d = ImageDraw.Draw(img)
    if kind == "short":
        lab_y, num_y, num_size, lg, lg_y = 1080, 1170, 150, 420, 560
        if not with_logo:
            lab_y, num_y = 780, 870
    else:
        lab_y, num_y, num_size, lg, lg_y = 660, 750, 130, 360, 170
        if not with_logo:
            lab_y, num_y = 400, 490
    draw_mixed(d, (w / 2, lab_y), "দান করতে ফোন / PhonePe", font(58 if kind == "short" else 52), INK)
    draw_mixed(d, (w / 2, num_y), config.PHONE, font_latin(num_size), MAROON)
    if with_logo:
        img.alpha_composite(logo(lg), ((w - lg) // 2, lg_y))
    img.convert("RGB").save(path, quality=95)
    return path


# ---------- দৃশ্য (ক্লিপ) ----------

def compose_photo(src, out, w, h, scale=1.18):
    """ছবিকে পর্দার মাপে: মাপ না মিললে পেছনে ঝাপসা একই ছবি, সামনে পুরো ছবি (কাটা পড়ে না)।"""
    W, H = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
    with Image.open(src) as im0:
        im = ImageOps.exif_transpose(im0).convert("RGB")
    ar_img, ar_frame = im.width / im.height, W / H
    if abs(ar_img - ar_frame) / ar_frame < 0.18:
        r = max(W / im.width, H / im.height)
        im2 = im.resize((int(im.width * r) + 2, int(im.height * r) + 2), Image.LANCZOS)
        left, top = (im2.width - W) // 2, (im2.height - H) // 2
        canvas = im2.crop((left, top, left + W, top + H))
    else:
        r = max(W / im.width, H / im.height)
        bg = im.resize((int(im.width * r) + 2, int(im.height * r) + 2))
        left, top = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(28))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.25)
        r2 = min(W / im.width, H / im.height)
        fg = im.resize((max(1, int(im.width * r2)), max(1, int(im.height * r2))), Image.LANCZOS)
        bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
        canvas = bg
    canvas.save(out, quality=93)
    return out


def photo_clip(src, dur, kind, out, idx, date_overlay=None, workdir=None):
    f = config.FORMATS[kind]
    w, h, fps = f["w"], f["h"], config.FPS
    comp = compose_photo(src, (workdir or out.parent) / f"comp_{out.stem}.jpg", w, h)
    frames = max(2, int(round(dur * fps)))
    zin = idx % 2 == 0
    z = f"'min(1.0+0.10*on/{frames},1.10)'" if zin else f"'max(1.10-0.10*on/{frames},1.0)'"
    chain = (f"[0:v]zoompan=z={z}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
             f"setsar=1,trim=duration={dur:.3f},setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[b0]")
    inputs = ["-i", comp]
    last = "b0"
    if date_overlay:
        inputs += ["-i", date_overlay]
        chain += f";[b0][1:v]overlay=0:0[b1]"
        last = "b1"
    _encode(inputs, chain, last, dur, out)
    return out


def video_clip(src, dur, kind, out, offset=0.0, date_overlay=None, src_dur=0.0):
    """নিজের তোলা ভিডিওর একটা অংশ — নিজের শব্দ বন্ধ, মাপ না মিললে পেছনে ঝাপসা।"""
    f = config.FORMATS[kind]
    w, h, fps = f["w"], f["h"], config.FPS
    loop = ["-stream_loop", "-1"] if src_dur and src_dur - offset < dur + 0.2 else []
    inputs = [*loop, "-ss", f"{offset:.2f}", "-i", src]
    chain = (f"[0:v]split=2[a][b];"
             f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:2,eq=brightness=-0.06[bg];"
             f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
             f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps},trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
             f"eq=saturation=1.06:contrast=1.03,fade=t=in:st=0:d=0.2[b0]")
    last = "b0"
    if date_overlay:
        inputs += ["-i", date_overlay]
        chain += f";[b0][1:v]overlay=0:0[b1]"
        last = "b1"
    _encode(inputs, chain, last, dur, out)
    return out


def still_clip(png, dur, kind, out, fade_in=0.35, zoom=True):
    f = config.FORMATS[kind]
    w, h, fps = f["w"], f["h"], config.FPS
    frames = max(2, int(round(dur * fps)))
    if zoom:
        chain = (f"[0:v]scale={int(w * 1.06) // 2 * 2}:{int(h * 1.06) // 2 * 2},"
                 f"zoompan=z='min(1.0+0.04*on/{frames},1.04)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                 f"d={frames}:s={w}x{h}:fps={fps},setsar=1,trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                 f"fade=t=in:st=0:d={fade_in}[b0]")
    else:
        chain = (f"[0:v]scale={w}:{h},setsar=1,fps={fps},trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                 f"fade=t=in:st=0:d={fade_in}[b0]")
    _encode(["-loop", "1", "-i", png], chain, "b0", dur, out)
    return out


def _encode(inputs, chain, last, dur, out):
    tmp = str(out) + ".tmp.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", chain, "-map", f"[{last}]",
         "-t", f"{dur:.3f}", "-r", str(config.FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-an", tmp])
    os.replace(tmp, out)


# ---------- শব্দ আর জোড়া ----------

def build_audio(voice_files, durations, music_path, out_path, workdir, tempo=1.0, real=()):
    """real = যে অংশগুলো আমাদের আসল কণ্ঠ: গতি বদলায় না, আর তখন মিউজিক পুরো বন্ধ।"""
    padded = []
    for i, (vf, d) in enumerate(zip(voice_files, durations)):
        p = workdir / f"a{i:02d}.wav"
        if i in real:
            af = (f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,afade=t=in:d=0.1,"
                  f"afade=t=out:st={max(0.0, d - 0.35):.3f}:d=0.35,apad=whole_dur={d:.3f}")
        else:
            af = (f"atempo={tempo:.3f}," if abs(tempo - 1) > 0.005 else "") + f"apad=whole_dur={d:.3f}"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", vf, "-vn", "-af", af, "-t", f"{d:.3f}",
             "-ar", "44100", "-ac", "2", p])
        padded.append(p)
    lst = workdir / "voice_list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in padded))
    voice = workdir / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", voice])
    if not music_path:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", voice, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
             "-ar", "44100", "-c:a", "aac", "-b:a", "192k", out_path])
        return out_path
    quiet, t = [], 0.0
    for i, d in enumerate(durations[:len(padded)]):
        if i in real:
            quiet.append(f"between(t,{t:.3f},{t + d:.3f})")
        t += d
    mute = f",volume=volume='if({'+'.join(quiet)},0,1)':eval=frame" if quiet else ""
    fc = ("[0:a]asplit=2[v][sc];[1:a]volume=0.42[m0];"
          "[m0][sc]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=420:makeup=1[md0];"
          f"[md0]anull{mute}[md];"
          "[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", voice, "-stream_loop", "-1", "-i", music_path,
         "-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", out_path])
    return out_path


def concat_video(clips, audio, out_path, workdir):
    lst = workdir / "clips.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips))
    silent = workdir / "video_silent.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])
    tmp = str(out_path) + ".tmp.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", audio, "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart", tmp])
    os.replace(tmp, out_path)
    return out_path


# ---------- থাম্বনেইল ----------

def thumbnail(src_photo, text, out_path, vertical=False):
    W, H = (1080, 1920) if vertical else (1280, 720)
    with Image.open(src_photo) as im0:
        im = ImageOps.exif_transpose(im0).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    left, top = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((left, top, left + W, top + H)).convert("RGBA")
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    if vertical:
        for y in range(H):
            a = int(200 * max(0.0, 1 - abs(y - H * 0.55) / (H * 0.35)))
            sd.line([(0, y), (W, y)], fill=(20, 10, 5, a))
    else:
        for x in range(W):
            sd.line([(x, 0), (x, H)], fill=(20, 10, 5, int(210 * max(0, 1 - x / (W * 0.75)))))
    im.alpha_composite(shade)
    d = ImageDraw.Draw(im)
    text = clean(text) or "মানুষের পাশে, মানুষের জন্য"
    if vertical:
        fnt, lines = fit_text(d, text, 920, 140, 80, 4)
        y = H * 0.55 - len(lines) * fnt.size * 0.62
        for i, l in enumerate(lines):
            draw_mixed(d, (W / 2, y), l, fnt, (255, 214, 64) if i % 2 == 0 else WHITE, 10)
            y += fnt.size * 1.25
        im.alpha_composite(logo(190), ((W - 190) // 2, 230))
    else:
        fnt, lines = fit_text(d, text, 760, 112, 66, 3)
        y = (H - len(lines) * fnt.size * 1.2) / 2
        for i, l in enumerate(lines):
            draw_mixed(d, (60, y), l, fnt, (255, 214, 64) if i % 2 == 0 else WHITE, 9, align="left")
            y += fnt.size * 1.2
        im.alpha_composite(logo(150), (W - 180, 30))
    im.convert("RGB").save(out_path, quality=92)
    return out_path
