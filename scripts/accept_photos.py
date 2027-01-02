#!/usr/bin/env python3
"""Take in the photos made by the (read-only) photo job, checking every file first.

Only these may come in: assets/photos/** and assets/spins/** pictures (.jpg/.webp that really are JPEG/WebP
pictures, no bigger than 25 MB) and the three photo lists in data/. No links, no folders elsewhere, no "..",
nothing that is not a picture. If anything in the package is wrong, nothing at all is taken in.

Usage: python3 scripts/accept_photos.py photos.tar
"""
import csv, io, json, re, shutil, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIC = re.compile(r"assets/(photos(/web|/thumb)?/[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.(jpg|jpeg|webp|png)|spins/\d{6}-\d{1,2}x[12]\.webp)")
LISTS = {"data/photos.csv", "data/photos_manifest.json", "data/photos_labels.json"}
DIRS = {"assets", "assets/photos", "assets/photos/web", "assets/photos/thumb", "assets/spins", "data"}
MAX = 25_000_000

def bad(msg): sys.exit(f"photo package refused: {msg}")

def main():
    src = Path(sys.argv[1])
    if not src.exists(): print("no photo package; keeping the photos as they are"); return
    files = {}
    with tarfile.open(src, "r:") as t:
        for m in t.getmembers():
            name = m.name.lstrip("./")
            if m.isdir():
                if name.rstrip("/") not in DIRS: bad(f"unexpected folder {name!r}")
                continue
            if not m.isfile(): bad(f"not a plain file: {name!r}")
            if ".." in name or name.startswith("/"): bad(f"bad path {name!r}")
            if m.size > MAX: bad(f"too big: {name!r}")
            data = t.extractfile(m).read()
            if name in LISTS:
                if name.endswith(".json"):
                    d = json.loads(data.decode("utf-8"))
                    if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in d.items()): bad(name)
                else:
                    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
                    for r in rows:
                        if set(r) != {"key", "image"} or not re.fullmatch(r"[a-z0-9]{1,80}", r["key"] or "") or not PIC.fullmatch(r["image"] or ""): bad(f"{name}: bad line {r!r}")
            elif name == "assets/photos/.gitkeep" and not data.strip():
                pass
            elif PIC.fullmatch(name):
                ext = name.rsplit(".", 1)[1]
                ok = {"jpg": data[:3] == b"\xff\xd8\xff", "jpeg": data[:3] == b"\xff\xd8\xff", "png": data[:8] == b"\x89PNG\r\n\x1a\n",
                      "webp": data[:4] == b"RIFF" and data[8:12] == b"WEBP"}[ext]
                if not ok: bad(f"not a real picture: {name!r}")
            else:
                bad(f"unexpected file {name!r}")
            files[name] = data
    if "data/photos.csv" not in files: bad("the photo list is missing")
    # all checked: replace the photo folders with the new ones
    for d in ("assets/photos", "assets/spins"):
        keep = [n for n in files if n.startswith(d + "/")]
        if d == "assets/photos" and not keep: bad("no photos at all (refusing to empty the photo folder)")
        target = ROOT / d
        if target.exists():
            for f in target.rglob("*"):
                if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".webp", ".png"): f.unlink()
    for name, data in files.items():
        out = ROOT / name; out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(data)
    print(f"took in {sum(1 for n in files if n.startswith('assets/'))} photo files")

if __name__ == "__main__": main()
