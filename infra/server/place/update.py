#!/usr/bin/env python3
"""Brings place.py's country data up to date, once a month.

Downloads the npm package @ip-location-db/geo-whois-asn-country, checks it, and only then swaps the
folder place.py reads. If anything is wrong, the last good copy stays and this ends with an error.
It asks the npm registry for a file; it sends nothing about any visitor. Standard library only.

	update.py [state folder]        default /var/lib/realtyos-place
"""

import base64
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from place import read_ranges  # noqa: E402

REGISTRY = "https://registry.npmjs.org/"
PACKAGE = "@ip-location-db/geo-whois-asn-country"
FILES = {"package/geo-whois-asn-country-ipv4-num.csv": "v4.csv", "package/geo-whois-asn-country-ipv6-num.csv": "v6.csv"}
MB = 1024 * 1024
LEAST = {"v4": 100_000, "v6": 50_000, "countries": 200}
MUST_HAVE = ("LK", "IN", "US", "GB", "DE", "AE", "JP", "AU", "CA", "SG", "BR", "ZA")


def get(url, most):
	if not url.startswith(REGISTRY):
		raise ValueError("the download is not on the npm registry")
	with urllib.request.urlopen(url, timeout=60) as r:
		data = r.read(most + 1)
	if len(data) > most:
		raise ValueError(f"larger than {most // MB} MB")
	return data


def newest():
	about = json.loads(get(f"{REGISTRY}{PACKAGE}/latest", MB))
	version = about["version"]
	if not re.fullmatch(r"[\w.-]{1,40}", version) or not version[0].isdigit():
		raise ValueError(f"an odd version: {version!r}")
	return version, about["dist"]["tarball"], about["dist"]["integrity"]


def unpack(archive, folder):
	"""Only the two files we know by name are read, whatever else is inside."""
	with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
		for inside, name in FILES.items():
			member = tar.getmember(inside)
			if not member.isfile() or member.size > 100 * MB:
				raise ValueError(f"{inside} is not what it should be")
			with tar.extractfile(member) as src, open(folder / name, "wb") as dst:
				shutil.copyfileobj(src, dst)


def check(folder, before=None):
	"""place.py can read it, it covers the world, and it is not wildly unlike the last one"""
	v4, v6 = read_ranges(folder)
	for ranges, name in ((v4, "v4"), (v6, "v6")):
		if len(ranges) < LEAST[name]:
			raise ValueError(f"only {len(ranges)} {name} ranges")
		seen = {bytes(ranges.countries[i : i + 2]).decode() for i in range(0, len(ranges.countries), 2)}
		missing = [c for c in MUST_HAVE if c not in seen]
		if missing or (name == "v4" and len(seen) < LEAST["countries"]):
			raise ValueError(f"{name} has {len(seen)} countries, without {missing}")
		if before:
			old = before[name]
			if not old / 2 <= len(ranges) <= old * 2:
				raise ValueError(f"{len(ranges)} {name} ranges, there were {old}")
	return {"v4": len(v4), "v6": len(v6)}


def install(state, version, archive):
	state = Path(state)
	current = state / "current"
	try:
		before = json.loads((current / "about.json").read_text())["ranges"]
	except (OSError, ValueError, KeyError):
		before = None
	new = state / f"new-{version}"
	shutil.rmtree(new, ignore_errors=True)
	new.mkdir(parents=True)
	try:
		unpack(archive, new)
		counts = check(new, before)
		(new / "about.json").write_text(json.dumps({"version": version, "ranges": counts}))
		shutil.rmtree(state / version, ignore_errors=True)
		new.rename(state / version)
	finally:
		shutil.rmtree(new, ignore_errors=True)
	was = os.readlink(current) if current.is_symlink() else None
	link = state / "next"
	link.unlink(missing_ok=True)
	link.symlink_to(version)
	link.replace(current)  # one step: place.py finds the old folder or the new one, never half of each
	for old in state.iterdir():
		if old.is_dir() and not old.is_symlink() and old.name not in (version, was):
			shutil.rmtree(old)
	return counts


def main(state="/var/lib/realtyos-place"):
	version, url, integrity = newest()
	made = re.search(r"(20\d\d)(\d\d)(\d\d)\d\d$", version)
	if made and (datetime.date.today() - datetime.date(*map(int, made.groups()))).days > 100:
		print(f"warning: the newest data is from {'-'.join(made.groups())}, the source may have stopped", file=sys.stderr)
	current = Path(state) / "current"
	if current.is_symlink() and os.readlink(current) == version:
		return print(f"already have {version}")
	archive = get(url, 60 * MB)
	if integrity != "sha512-" + base64.b64encode(hashlib.sha512(archive).digest()).decode():
		raise ValueError("the download is damaged")
	print(f"now {version}: {install(state, version, archive)}")


if __name__ == "__main__":
	main(*sys.argv[1:2])
