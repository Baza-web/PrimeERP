#!/usr/bin/env python3
"""python3 -B test_place.py -- made-up ranges, nothing downloaded."""

import contextlib
import io
import ipaddress
import json
import os
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import place  # noqa: E402
import update  # noqa: E402

TABLE = HERE.parents[2] / "website" / "content" / "money.json"


def row(first, last, country):
	return f"{int(ipaddress.ip_address(first))},{int(ipaddress.ip_address(last))},{country}\n"


V4 = row("20.0.0.0", "20.0.0.255", "LK") + row("20.0.1.0", "20.0.1.255", "IN") + row("30.0.0.0", "30.0.255.255", "US") + row("30.0.9.0", "30.0.9.15", "DE") + row("40.0.0.0", "40.0.0.255", "NG")
V6 = row("2a00:1::", "2a00:1:ffff:ffff:ffff:ffff:ffff:ffff", "JP") + row("2a00:2::", "2a00:2::ff", "LK")


def folder(at, v4=V4, v6=V6):
	at = Path(at)
	at.mkdir(parents=True, exist_ok=True)
	(at / "v4.csv").write_text(v4)
	(at / "v6.csv").write_text(v6)
	return at


class Find(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.tmp = tempfile.TemporaryDirectory()
		cls.places = place.load(folder(cls.tmp.name), TABLE)

	@classmethod
	def tearDownClass(cls):
		cls.tmp.cleanup()

	def test_countries(self):
		for address, answer in {
			"20.0.0.0": ("LK", "LKR"), "20.0.0.255": ("LK", "LKR"), "20.0.1.7": ("IN", "INR"), "30.0.0.1": ("US", "USD"),
			"30.0.9.15": ("DE", "EUR"), "30.0.9.16": ("US", "USD"),  # a range inside a wider one
			"40.0.0.9": ("NG", "USD"),  # known country, no fixed price: USD
			"2a00:1::5": ("JP", "JPY"), "2a00:2::ff": ("LK", "LKR"), "2a00:2::100": ("", "USD"),
			"::ffff:20.0.0.9": ("LK", "LKR"),
			"19.255.255.255": ("", "USD"), "20.0.2.0": ("", "USD"), "99.0.0.1": ("", "USD"),
		}.items():
			self.assertEqual(self.places.find(address), answer, address)

	def test_private_and_malformed(self):
		for address in ("10.0.0.1", "127.0.0.1", "192.168.1.1", "100.64.0.1", "::1", "fe80::1%eth0", "fc00::1", "", None, "abc", "20.0.0", "20.0.0.1, 30.0.0.1", "20.0.0.1:443", "020.0.0.1", "1" * 500):
			self.assertEqual(self.places.find(address), ("", "USD"), address)

	def test_no_files(self):
		with contextlib.redirect_stderr(io.StringIO()) as said:
			self.assertEqual(place.load("/nowhere", TABLE).find("20.0.0.1"), ("", "USD"))
			self.assertEqual(place.load(self.tmp.name, "/nowhere").find("20.0.0.1"), ("LK", "USD"))
		self.assertIn("no country data", said.getvalue())

	def test_a_damaged_file_is_refused(self):
		for text in ("hello\n", "5,4,LK\n", "9,10,LK\n1,2,IN\n", "1,2,lk\n", "1,99999999999,LK\n"):
			with self.assertRaises((ValueError, OverflowError)):
				place.Ranges(4).read([line + "\n" for line in text.splitlines()])


class Web(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		place.Handler.places = place.load(folder(tmp.name), TABLE)
		self.server = place.Server(("127.0.0.1", 0), place.Handler)
		threading.Thread(target=self.server.serve_forever, daemon=True).start()
		self.addCleanup(self.server.server_close)
		self.addCleanup(self.server.shutdown)

	def ask(self, headers, path="/place"):
		opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
		return opener.open(urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}", headers=headers), timeout=5)

	def test_answer_and_silence(self):
		with contextlib.redirect_stderr(io.StringIO()) as said, contextlib.redirect_stdout(said):
			with self.ask({"X-Place-Address": "20.0.0.1"}) as r:
				self.assertEqual(json.load(r), {"country": "LK", "currency": "LKR"})
				self.assertEqual(r.headers["Cache-Control"], "no-store")
			with self.assertRaises(urllib.error.HTTPError) as e:
				self.ask({}, "/other")
			e.exception.close()
		self.assertEqual(said.getvalue(), "")

	def test_other_headers_are_not_believed(self):
		# Caddy overwrites X-Place-Address; the usual ones a visitor may try are never read
		for name in ("X-Forwarded-For", "X-Real-IP", "Forwarded", "CF-Connecting-IP", "True-Client-IP"):
			with self.ask({name: "20.0.0.1"}) as r:
				self.assertEqual(json.load(r), {"country": "", "currency": "USD"}, name)
		with self.ask({"X-Place-Address": "30.0.0.1", "X-Forwarded-For": "20.0.0.1"}) as r:
			self.assertEqual(json.load(r)["country"], "US")


class Update(unittest.TestCase):
	def archive(self, v4=V4, v6=V6, **extra):
		out = io.BytesIO()
		with tarfile.open(fileobj=out, mode="w:gz") as tar:
			for name, text in {**dict(zip(update.FILES, (v4, v6))), **extra}.items():
				info = tarfile.TarInfo(name)
				info.size = len(text)
				tar.addfile(info, io.BytesIO(text.encode()))
		return out.getvalue()

	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.state = Path(tmp.name)
		for p in (mock.patch.object(update, "LEAST", {"v4": 3, "v6": 2, "countries": 3}), mock.patch.object(update, "MUST_HAVE", ("LK",))):
			p.start()
			self.addCleanup(p.stop)

	def test_swap_and_last_good_copy(self):
		update.install(self.state, "1", self.archive())
		update.install(self.state, "2", self.archive(**{"../../evil": "x"}))
		self.assertEqual(os.readlink(self.state / "current"), "2")
		for wrong in (self.archive(v4="nonsense\n"), self.archive(v4=V4[: V4.index("\n") + 1]), self.archive(v4=V4.replace("LK", "FR")), self.archive(v6=""), self.archive(v4=V4 + "".join(row(f"41.0.{i}.0", f"41.0.{i}.9", "FR") for i in range(20)))):
			with self.assertRaises(ValueError):
				update.install(self.state, "3", wrong)
			self.assertEqual(os.readlink(self.state / "current"), "2")
			self.assertEqual(place.load(self.state / "current", TABLE).find("20.0.0.1"), ("LK", "LKR"))
		update.install(self.state, "4", self.archive())
		self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["2", "4", "current"])

	def test_a_damaged_download_changes_nothing(self):
		good = self.archive()
		with mock.patch.object(update, "newest", return_value=("9", "x", "sha512-wrong")), mock.patch.object(update, "get", return_value=good):
			with self.assertRaises(ValueError):
				update.main(self.state)
		self.assertFalse((self.state / "current").exists())

	def test_only_the_registry(self):
		with self.assertRaises(ValueError):
			update.get("https://example.com/x.tgz", 10)


if __name__ == "__main__":
	unittest.main()
