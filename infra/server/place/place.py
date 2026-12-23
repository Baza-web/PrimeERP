#!/usr/bin/env python3
"""Tells the RealtyOS website which country a visitor is in and which currency that country sees.

	GET /place  ->  {"country": "LK", "currency": "LKR"}

The address comes only from the X-Place-Address header, which Caddy writes itself over anything the
visitor sent. It is looked up in memory and forgotten: nothing is logged, stored or sent anywhere.
Anything unclear (no header, a private address, no data file) is answered with USD.
Standard library only. Settings: PLACE_PORT, PLACE_DATA (folder with v4.csv and v6.csv), PLACE_TABLE
(the website's content/money.json, the one table of countries and currencies).
"""

import ipaddress
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HEADER = "X-Place-Address"
MAIN = "USD"


class Ranges:
	"""Sorted, inclusive address ranges, kept as plain bytes: about 34 bytes for each IPv6 range."""

	def __init__(self, width):
		self.width = width  # 4 bytes for IPv4, 16 for IPv6
		self.starts, self.ends, self.countries = bytearray(), bytearray(), bytearray()

	def __len__(self):
		return len(self.countries) // 2

	def read(self, lines):
		"""lines of `start,end,CC`, addresses as whole numbers. Anything odd stops the file being used."""
		last = -1
		for line in lines:
			found = re.fullmatch(r"(\d{1,39}),(\d{1,39}),([A-Z]{2})\s*", line, re.ASCII)
			if not found:
				raise ValueError(f"not a range: {line[:80]!r}")
			start, end = int(found[1]), int(found[2])
			if start < last or end < start:
				raise ValueError(f"out of order: {line[:80]!r}")
			last = start
			self.starts += start.to_bytes(self.width, "big")
			self.ends += end.to_bytes(self.width, "big")
			self.countries += found[3].encode()
		return self

	def country(self, number):
		want, w = number.to_bytes(self.width, "big"), self.width
		low, high = 0, len(self)
		while low < high:  # the first range that starts after the address
			middle = (low + high) // 2
			if self.starts[middle * w : middle * w + w] <= want:
				low = middle + 1
			else:
				high = middle
		# a few ranges lie inside a wider one, so look back a little for one that reaches this far
		for i in range(low - 1, max(-1, low - 9), -1):
			if self.ends[i * w : i * w + w] >= want:
				return self.countries[i * 2 : i * 2 + 2].decode()
		return ""


class Places:
	def __init__(self, v4=None, v6=None, currency_of=None):
		self.v4, self.v6 = v4 or Ranges(4), v6 or Ranges(16)
		self.currency_of = currency_of or {}

	def find(self, address):
		"""(country, currency) for an address as text"""
		try:
			ip = ipaddress.ip_address(address or "")
		except ValueError:
			return "", MAIN
		ip = getattr(ip, "ipv4_mapped", None) or ip
		if not ip.is_global:
			return "", MAIN
		country = (self.v4 if ip.version == 4 else self.v6).country(int(ip))
		return country, self.currency_of.get(country, MAIN)


def read_ranges(folder):
	out = []
	for name, width in (("v4.csv", 4), ("v6.csv", 16)):
		with open(Path(folder) / name, encoding="ascii") as f:
			out.append(Ranges(width).read(f))
	return out


def read_table(path):
	"""country -> currency, from the website's money.json"""
	table = json.loads(Path(path).read_text("utf-8"))["currencies"]
	return {country: currency for currency, row in table.items() for country in row["countries"]}


def load(data, table):
	"""Never fails: without its files the service still answers, with USD."""
	v4 = v6 = currency_of = None
	try:
		v4, v6 = read_ranges(data)
	except (OSError, ValueError) as e:
		print(f"no country data, everyone sees {MAIN}: {type(e).__name__}", file=sys.stderr)
	try:
		currency_of = read_table(table)
	except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
		print(f"no currency table, everyone sees {MAIN}: {type(e).__name__}", file=sys.stderr)
	return Places(v4, v6, currency_of)


class Handler(BaseHTTPRequestHandler):
	places = Places()
	timeout = 5
	server_version, sys_version = "place", ""

	def do_GET(self):
		if self.path.split("?")[0] != "/place":
			return self.answer(404, {})
		sent = self.headers.get_all(HEADER) or []
		country, currency = self.places.find(sent[0].strip() if len(sent) == 1 else "")
		self.answer(200, {"country": country, "currency": currency})

	def answer(self, status, body):
		body = json.dumps(body).encode()
		self.send_response(status)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.send_header("Cache-Control", "no-store")
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *args):
		"""no log of who asked"""


class Server(ThreadingHTTPServer):
	daemon_threads = True

	def handle_error(self, request, client_address):
		"""a dropped connection is nobody's business either"""


def main():
	handed = os.environ.get("CREDENTIALS_DIRECTORY")  # systemd's copy of the table, see the unit
	table = os.environ.get("PLACE_TABLE") or (f"{handed}/money.json" if handed else "/opt/realtyos-site/src/website/content/money.json")
	Handler.places = load(os.environ.get("PLACE_DATA", "/var/lib/realtyos-place/current"), table)
	server = Server(("127.0.0.1", int(os.environ.get("PLACE_PORT", "8091"))), Handler)
	print(f"ready: {len(Handler.places.v4)} IPv4 and {len(Handler.places.v6)} IPv6 ranges, {len(Handler.places.currency_of)} countries with their own currency", flush=True)
	server.serve_forever()


if __name__ == "__main__":
	main()
