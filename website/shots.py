#!/usr/bin/env python3
"""Turns screenshots into the pictures the pages use: public/assets/shots/<name>.webp and a half
size <name>-s.webp for phones. Empty space at the bottom is cut off. Needs Pillow.

	python3 shots.py folder/of/pngs [name ...]"""
import sys
from pathlib import Path

from PIL import Image, ImageChops

OUT = Path(__file__).resolve().parent / "public" / "assets" / "shots"
src, only = Path(sys.argv[1]), sys.argv[2:]
for f in sorted(src.glob("*.png")):
	if only and f.stem not in only:
		continue
	im = Image.open(f).convert("RGB")
	w, h = im.size
	# rows that are one flat colour from edge to edge, counted from the bottom
	strip = im.crop((int(w * 0.03), 0, w - int(w * 0.01), h))
	flat = ImageChops.difference(strip, Image.new("RGB", strip.size, strip.getpixel((5, h - 5)))).convert("L").point(lambda v: 255 if v > 9 else 0)
	box = flat.getbbox()
	if box and w > h:
		im = im.crop((0, 0, w, min(h, max(box[3] + 40, int(w * 0.42)))))
	for name, wide in ((f.stem, 1500 if w > h else 780), (f.stem + "-s", 760 if w > h else 400)):
		small = im.resize((wide, round(im.height * wide / im.width)), Image.LANCZOS)
		small.save(OUT / f"{name}.webp", quality=80, method=6)
	print(f.stem, small.size, (OUT / f"{f.stem}.webp").stat().st_size // 1024, "KB")
