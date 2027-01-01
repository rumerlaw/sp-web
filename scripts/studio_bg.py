#!/usr/bin/env python3
"""Put a plant photo on a smooth, warm grey-beige studio background (no shadow).

The plant (and its pot) keep their ORIGINAL pixels: only what is around them is replaced.
The background-removal model runs here, on the GitHub build machine. Nothing is sent anywhere.
If anything looks wrong (nothing found, or the "plant" fills the whole photo) the photo is left as it was.

Used by sync_photos.py for photos taken in the plant app (named 000001.jpg, 000002.jpg, ...).
Test:  python3 scripts/studio_bg.py in.jpg out.jpg
"""
import subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageOps

REMBG = "rembg[cpu]==2.0.100"        # installed only when a new photo needs it, so normal runs stay quick
MODEL = "birefnet-general"          # the most careful cut-out (clear pots, spines, thin leaves)
# warm studio grey-beige like the example photo: a little deeper at the top corners, lighter toward the floor
TOP, MID, BOTTOM = (178, 164, 153), (196, 182, 172), (221, 207, 198)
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
    """a smooth studio backdrop: soft fade from top to floor, gently darker in the top corners, no shadow"""
    import numpy as np
    y = np.linspace(0, 1, h)[:, None]; x = np.linspace(-1, 1, w)[None, :]
    top, mid, bot = (np.array(c, float) for c in (TOP, MID, BOTTOM))
    a = np.clip(y / 0.5, 0, 1)[..., None]; b = np.clip((y - 0.5) / 0.5, 0, 1)[..., None]
    col = np.where(y[..., None] < 0.5, top + (mid - top) * a, mid + (bot - mid) * b)
    col = np.broadcast_to(col, (h, w, 3)).copy()
    vign = 1 - 0.07 * (x ** 2)[..., None] * (1 - y)[..., None]      # corners a touch darker near the top
    col *= vign
    col += np.random.default_rng(1).normal(0, 0.6, col.shape)         # a whisper of grain so it never bands
    return Image.fromarray(np.clip(col, 0, 255).astype("uint8"), "RGB")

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
    # keep every part of the plant and pot: fill any holes inside the shape (a clear pot, gaps between leaves
    # are NOT holes because they reach the outside), then soften the edge very slightly
    try:
        import numpy as np
        from scipy import ndimage
        m = np.asarray(mask).astype(float)
        solid = ndimage.binary_fill_holes(m > 128)
        m = np.maximum(m, solid * 255.0)
        mask = Image.fromarray(m.clip(0, 255).astype("uint8"), "L")
    except ImportError:
        pass
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
    plant, pmask = small.crop(box), mask.crop(box)
    bw, bh = plant.size
    # 4:5 portrait like the other photos on the site; the plant fills about 84% of the height, centred, a little low
    H = max(int(bh / 0.84), int(bw / 0.80 * 5 / 4)); W = int(H * 4 / 5)
    out = _background(W, H)
    x, y = (W - bw) // 2, int(H * 0.925) - bh
    y = max(int(H * 0.04), y)
    out.paste(plant, (x, y), pmask)
    return out

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with Image.open(src) as im: r = studio(im)
    if r is None: print("kept as it was"); Image.open(src).convert("RGB").save(dst, "JPEG", quality=88)
    else: r.save(dst, "JPEG", quality=88); print("done", r.size)
