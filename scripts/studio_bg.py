#!/usr/bin/env python3
"""Put a plant photo on a smooth, warm grey-beige studio background (with a faint shadow under the pot).

The plant (and its pot) keep their ORIGINAL pixels: only what is around them is replaced.
The background-removal model runs here, on the GitHub build machine. Nothing is sent anywhere.
If anything looks wrong (nothing found, or the "plant" fills the whole photo) the photo is left as it was.

Used by sync_photos.py for photos taken in the plant app (named 000001.jpg, 000002.jpg, ...).
Test:  python3 scripts/studio_bg.py in.jpg out.jpg
"""
import subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageOps

REMBG = "rembg[cpu]==2.0.100"        # installed only when a new photo needs it, so normal runs stay quick
REMOVE_TAGS = False   # name tags are taken out by hand before the photo; True turns the automatic removal back on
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

def _mask(small):
    rembg = _rembg()
    # soft edges are kept (no hard threshold), so a clear plastic pot stays see-through instead of being cut off
    mask = rembg.remove(small, session=_session, only_mask=True, post_process_mask=False)
    return mask if mask.size == small.size else mask.resize(small.size)

_clipseg = None
def _tag_model():
    """a small open model that finds things described in words (CLIPSeg); installed only when a new app photo arrives"""
    global _clipseg
    if _clipseg is None:
        try:
            import torch, transformers, cv2  # noqa
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "torch==2.5.1", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True, timeout=900)
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers==4.46.3", "opencv-python-headless==4.10.0.84"], check=True, timeout=900)
        from transformers import CLIPSegProcessor, CLIPSegForImageSegmentation
        name = "CIDAS/clipseg-rd64-refined"
        _clipseg = (CLIPSegProcessor.from_pretrained(name), CLIPSegForImageSegmentation.from_pretrained(name).eval())
    return _clipseg

def _find_tag(small, mask):
    """The plant's name tag (the white plastic label stuck in the soil). The word model says roughly where it is;
    only light, colourless pixels there count, so leaves, spines and the pot are left alone.
    Returns a 0/255 numpy mask of the tag (a little wider), or None."""
    proc, model = _tag_model()          # installs the model the first time
    import numpy as np, torch
    from scipy import ndimage
    # look only at the plant and pot (with a margin), so a small tag is big enough for the model to see
    subj0 = np.asarray(mask) > 64
    ys, xs = np.nonzero(subj0)
    if not len(ys): return None
    pad = int(0.06 * max(small.size))
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad); x1, y1 = min(small.width, xs.max() + pad), min(small.height, ys.max() + pad)
    crop = small.crop((x0, y0, x1, y1))
    prompts = ["a white plastic plant label tag", "a plant name tag stuck in soil", "a white label with writing"]
    with torch.no_grad():
        inp = proc(text=prompts, images=[crop] * len(prompts), padding=True, return_tensors="pt")
        p = torch.sigmoid(model(**inp, interpolate_pos_encoding=True).logits).max(dim=0).values.numpy()
    p = np.asarray(Image.fromarray((p * 255).astype("uint8")).resize(crop.size, Image.BILINEAR)) / 255.0
    prob = np.zeros((small.height, small.width)); prob[y0:y1, x0:x1] = p
    top = prob.max()
    where = prob > max(0.2, 0.55 * top)
    print(f"  name tag check: strongest {top:.2f}, tag-like area {where.mean()*100:.1f}%")
    if top < 0.2: return None
    a = np.asarray(small).astype(float) / 255.0
    mx, mn = a.max(axis=2), a.min(axis=2); sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    subj = np.asarray(mask) > 64
    light = (mx > 0.5) & (sat < 0.4) & ndimage.binary_dilation(where, iterations=6) & ndimage.binary_dilation(subj, iterations=4)
    light = ndimage.binary_fill_holes(ndimage.binary_closing(light, iterations=3))   # the printed name on the tag too
    lab, n = ndimage.label(light)
    if n == 0: return None
    out = np.zeros(light.shape, bool); area_s = max(1, subj.sum())
    for k, sl in enumerate(ndimage.find_objects(lab), start=1):
        comp = lab[sl] == k
        if comp.sum() < 0.0015 * area_s: continue
        if (where[sl] & comp).sum() < 0.3 * comp.sum(): continue     # mostly inside what the model called a tag
        out[sl] |= comp
    print(f"  name tag check: light pixels there {int(light.sum())}, pieces {n}, kept {int(out.sum())} of subject {int(area_s)}")
    if not out.any() or out.sum() > 0.12 * area_s: return None       # nothing, or far too much: leave the photo alone
    return (ndimage.binary_dilation(out, iterations=8) * 255).astype("uint8")

def studio(im):
    """im: a PIL image. Returns a new RGB image on the studio background, or None to keep the original."""
    _rembg()                          # installs the tools (numpy, scipy, opencv come with it) the first time
    import numpy as np
    from scipy import ndimage
    im = ImageOps.exif_transpose(im).convert("RGB")
    small = im.copy(); small.thumbnail((1600, 1600))
    mask = _mask(small)
    hist = mask.histogram(); cover = sum(hist[128:]) / float(small.width * small.height)
    if cover < 0.02 or cover > 0.92: return None                      # found nothing sensible: keep the photo as it was
    # one plant (with its pot) should be one solid shape; a scene with many plants breaks into pieces: keep that photo as it was
    lab, n = ndimage.label(np.asarray(mask) > 128)
    if n == 0: return None
    sizes = np.bincount(lab.ravel())[1:]
    if sizes.max() < 0.9 * sizes.sum(): return None
    # take out the plant's name tag: paint over it from what is around it, then cut the plant out again
    tag = None
    if REMOVE_TAGS:
        try: tag = _find_tag(small, mask)
        except Exception as e: print("name tag not checked:", type(e).__name__); tag = None
    if tag is not None:
        import cv2
        fixed = cv2.inpaint(np.asarray(small)[:, :, ::-1].copy(), tag, 7, cv2.INPAINT_TELEA)[:, :, ::-1]
        small = Image.fromarray(np.ascontiguousarray(fixed), "RGB")
        mask = _mask(small)
    if tag is not None:
        # where the tag stood against the background, the paint-over leaves a pale smudge: drop those pale, colourless
        # pixels so the backdrop shows there (soil and leaves are dark or green, so they stay)
        f = np.asarray(small).astype(float) / 255.0
        fmx, fmn = f.max(axis=2), f.min(axis=2); fsat = np.where(fmx > 0, (fmx - fmn) / np.maximum(fmx, 1e-6), 0)
        green = (f[..., 1] > f[..., 0] * 1.06) & (f[..., 1] > f[..., 2] * 1.06) & (fsat > 0.2)
        cand = (tag > 0) & ~green & (fmx > 0.28) & (fsat < 0.4)
        # only the part that reaches the open background (where the tag stuck up); the part inside the pot stays soil
        outside = (np.asarray(mask) < 64) & (tag == 0)
        lab, n = ndimage.label(cand)
        pale = np.zeros(cand.shape, bool)
        if n:
            touch = ndimage.binary_dilation(outside, iterations=3)
            for k in range(1, n + 1):
                comp = lab == k
                if (comp & touch).any(): pale |= comp
        pale = ndimage.binary_dilation(pale, iterations=2) & ndimage.binary_dilation(tag > 0, iterations=3) & ~green
        mk = np.asarray(mask).copy(); mk[pale] = 0
        mask = Image.fromarray(mk, "L")
        tag_drop = pale
    else:
        tag_drop = None
    box = mask.point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box: return None
    # keep every part of the plant and pot: fill any holes inside the shape (gaps between leaves reach the outside,
    # so they are not holes), then soften the edge very slightly
    m = np.asarray(mask).astype(float)
    solid = ndimage.binary_fill_holes(m > 128)
    m = np.maximum(m, solid * 255.0)
    if tag_drop is not None: m[tag_drop] = 0           # don't let the hole-filling bring the tag's spot back
    mask = Image.fromarray(m.clip(0, 255).astype("uint8"), "L").filter(ImageFilter.GaussianBlur(0.6))
    plant, pmask = small.crop(box), mask.crop(box)
    bw, bh = plant.size
    # 4:5 portrait like the other photos on the site; the plant fills about 84% of the height, centred, a little low
    H = max(int(bh / 0.84), int(bw / 0.80 * 5 / 4)); W = int(H * 4 / 5)
    out = _background(W, H)
    x, y = (W - bw) // 2, int(H * 0.925) - bh
    y = max(int(H * 0.04), y)
    # a faint soft shadow under the pot, so it sits on the surface instead of floating (never on the plant itself)
    pm = np.asarray(pmask) > 128
    rows = np.nonzero(pm.any(axis=1))[0]
    if len(rows):
        last = rows[-1]; band = pm[max(0, last - max(3, bh // 25)):last + 1].any(axis=0); cols = np.nonzero(band)[0]
        if len(cols):
            x0, x1, fy = x + cols[0], x + cols[-1], y + last; fw = float(x1 - x0)
            sh = Image.new("L", (W, H), 0)
            ImageDraw.Draw(sh).ellipse([x0 - fw * 0.06, fy - fw * 0.045, x1 + fw * 0.06, fy + fw * 0.06], fill=105)
            sh = sh.filter(ImageFilter.GaussianBlur(max(3.0, fw * 0.055)))
            out = Image.composite(Image.new("RGB", (W, H), (150, 134, 122)), out, sh)
    out.paste(plant, (x, y), pmask)
    return out

def spin(sheet, n, rings, cols=6):
    """A 360° view from the plant app: 'sheet' holds n*rings video frames in rows of 6 (ring 1 = level, ring 2 = a
    bit higher). Every frame gets the same studio background, faint shadow and the SAME framing (so the plant turns
    in place instead of jumping about). Returns one picture with all frames side by side (n across, one row per ring),
    or None if the frames can't be used."""
    _rembg()
    import numpy as np
    from scipy import ndimage
    sheet = sheet.convert("RGB"); total = n * rings; rows = -(-total // cols)
    fw, fh = sheet.width // cols, sheet.height // rows
    if fw < 50 or fh < 50: return None
    frames = [sheet.crop(((i % cols) * fw, (i // cols) * fh, (i % cols + 1) * fw, (i // cols + 1) * fh)) for i in range(total)]
    masks = []
    for f in frames:
        m = np.asarray(_mask(f)).astype(float)
        solid = ndimage.binary_fill_holes(m > 128)
        masks.append(np.maximum(m, solid * 255.0).clip(0, 255).astype("uint8"))
    good = [m for m in masks if 0.01 < (m > 128).mean() < 0.92]
    if len(good) < total * 0.7: return None
    union = np.zeros_like(masks[0], bool)
    for m in good: union |= m > 128
    ys, xs = np.nonzero(union)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    bw, bh = bx1 - bx0, by1 - by0
    H = 600; W = 480
    sc = min(H * 0.84 / bh, W * 0.90 / bw)
    pw, ph = max(1, int(bw * sc)), max(1, int(bh * sc))
    x, y = (W - pw) // 2, int(H * 0.925) - ph
    y = max(int(H * 0.04), y)
    bg = _background(W, H)
    out = Image.new("RGB", (W * n, H * rings))
    for i, (f, m) in enumerate(zip(frames, masks)):
        plant = f.crop((bx0, by0, bx1, by1)).resize((pw, ph), Image.LANCZOS)
        pm = Image.fromarray(m, "L").crop((bx0, by0, bx1, by1)).resize((pw, ph), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.5))
        img = bg.copy()
        pa = np.asarray(pm) > 128; rws = np.nonzero(pa.any(axis=1))[0]
        if len(rws):
            last = rws[-1]; band = pa[max(0, last - max(3, ph // 25)):last + 1].any(axis=0); cl = np.nonzero(band)[0]
            if len(cl):
                x0, x1, fy = x + cl[0], x + cl[-1], y + last; ww = float(x1 - x0)
                sh = Image.new("L", (W, H), 0)
                ImageDraw.Draw(sh).ellipse([x0 - ww * 0.06, fy - ww * 0.045, x1 + ww * 0.06, fy + ww * 0.06], fill=105)
                sh = sh.filter(ImageFilter.GaussianBlur(max(3.0, ww * 0.055)))
                img = Image.composite(Image.new("RGB", (W, H), (150, 134, 122)), img, sh)
        img.paste(plant, (x, y), pm)
        out.paste(img, ((i % n) * W, (i // n) * H))
    return out

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with Image.open(src) as im: r = studio(im)
    if r is None: print("kept as it was"); Image.open(src).convert("RGB").save(dst, "JPEG", quality=88)
    else: r.save(dst, "JPEG", quality=88); print("done", r.size)
