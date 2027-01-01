#!/usr/bin/env python3
"""Put a plant photo on a smooth, warm-white studio background.

The plant (and its pot) keep their ORIGINAL pixels: only what is around them is replaced.
The background-removal model runs here, on the GitHub build machine. Nothing is sent anywhere.
If anything looks wrong (nothing found, or the "plant" fills the whole photo) the photo is left as it was.

Used by sync_photos.py for photos taken in the plant app (named 000001.jpg, 000002.jpg, ...).
Test:  python3 scripts/studio_bg.py in.jpg out.jpg
"""
import subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageOps

REMBG = "rembg[cpu]==2.0.100"        # installed only when a new photo needs it, so normal runs stay quick
MODEL = "isnet-general-use"
TOP, BOTTOM = (251, 248, 243), (238, 231, 221)   # warm white, a touch deeper toward the floor
_session = None

def _rembg():
    global _session
    try:
        import rembg
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", REMBG], check=True, timeout=600)
        import rembg
    if _session is None: _session = rembg.new_session(MODEL)
    return rembg

def _background(w, h):
    """a soft vertical fade from warm white to a slightly deeper warm white, with a gentle glow behind the plant"""
    bg = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(bg)
    for y in range(h):
        t = (y / max(1, h - 1)) ** 1.6
        px.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse([w * 0.08, h * 0.05, w * 0.92, h * 0.80], fill=70)
    return Image.composite(Image.new("RGB", (w, h), (253, 251, 247)), bg, glow.filter(ImageFilter.GaussianBlur(w * 0.12)))

def studio(im):
    """im: a PIL image. Returns a new RGB image on the studio background, or None to keep the original."""
    im = ImageOps.exif_transpose(im).convert("RGB")
    small = im.copy(); small.thumbnail((1600, 1600))
    rembg = _rembg()
    mask = rembg.remove(small, session=_session, only_mask=True, post_process_mask=True)
    if mask.size != small.size: mask = mask.resize(small.size)
    hist = mask.histogram(); cover = sum(hist[128:]) / float(small.width * small.height)
    if cover < 0.02 or cover > 0.92: return None                      # found nothing sensible: keep the photo as it was
    # one plant (with its pot) should be one solid shape; a scene with many plants breaks into pieces: keep that photo as it was
    try:
        import numpy as np
        from scipy import ndimage
        lab, n = ndimage.label(np.asarray(mask) > 128)
        if n == 0: return None
        sizes = np.bincount(lab.ravel())[1:]
        if sizes.max() < 0.9 * sizes.sum(): return None
    except ImportError:
        pass
    box = mask.point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box: return None
    # a hair tighter edge so none of the old background shows as a halo, then soften it
    mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    plant, pmask = small.crop(box), mask.crop(box)
    bw, bh = plant.size
    # 4:5 portrait like the other photos on the site; the plant fills about 78% of the height, centred, a little low
    H = max(int(bh / 0.78), int(bw / 0.82 * 5 / 4)); W = int(H * 4 / 5)
    out = _background(W, H)
    x, y = (W - bw) // 2, int(H * 0.90) - bh
    y = max(int(H * 0.04), y)
    # soft shadow on the "floor" under the plant
    sh = Image.new("L", (W, H), 0)
    fy = y + bh
    ImageDraw.Draw(sh).ellipse([x + bw * 0.12, fy - bh * 0.035, x + bw * 0.88, fy + bh * 0.035], fill=95)
    out = Image.composite(Image.new("RGB", (W, H), (150, 135, 118)), out, sh.filter(ImageFilter.GaussianBlur(max(4, bw * 0.045))))
    out.paste(plant, (x, y), pmask)
    return out

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with Image.open(src) as im: r = studio(im)
    if r is None: print("kept as it was"); Image.open(src).convert("RGB").save(dst, "JPEG", quality=88)
    else: r.save(dst, "JPEG", quality=88); print("done", r.size)
