# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Sample data for a business's site: every module filled with made-up Sri Lankan records, so the
system can be shown and tried before real figures go in, and one command to take it all away.

    bench --site <site> execute primeos.demo.load   --kwargs "{'confirm': '<site>'}"
    bench --site <site> execute primeos.demo.remove --kwargs "{'confirm': '<site>'}"
    bench --site <site> execute primeos.demo.status

The records are made through the app's own flows (a home is sold by a quotation, a reservation, a
signed agreement, a plan and receipts), so they behave exactly like real ones. Each is listed in
`Demo Record`; `remove` takes away what is listed there and nothing else, and stops, naming the
records, if a person has changed a sample record or tied a real one to it. Every person, business,
phone number and email in it is invented. See docs/DECISIONS.md D19."""

from primeos.demo.loader import load
from primeos.demo.registry import names, status
from primeos.demo.removal import remove

__all__ = ["load", "names", "remove", "status"]
