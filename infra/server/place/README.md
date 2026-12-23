# /place: which currency a visitor sees

`place.py` answers `GET /place` with the visitor's country and currency, e.g. `{"country": "LK", "currency": "LKR"}`. The website changes its prices from US dollars to that. If this service is down, the website stays in dollars.

- It listens on 127.0.0.1:8091 only. The address comes from `X-Place-Address`, which Caddy writes itself over anything the visitor sent.
- Addresses are looked up in memory and forgotten. There is no log of them and nothing is sent outside. (Caddy logs an error of its own, with the address, only if this service is down.)
- Which country sees which currency is in `website/content/money.json` and nowhere else.
- It uses about 30 MB. The unit stops it at 100 MB.

## The data

`update.py` fetches the npm package `@ip-location-db/geo-whois-asn-country` once a month, checks it and swaps it in one step. A bad download changes nothing.

**The package has stopped.** Its own page says that updates through npm have ended and that the published data has errors; the newest is from 17 June 2026. It still works, but it will age: `update.py` prints a warning. Another source has to be chosen. The same project now publishes on its GitHub releases page.

The package is CC0, with registry data from the Number Resource Organization (nro.net) under CC BY 4.0.

## Install, as root

The website commit with `content/money.json` must be in `/opt/realtyos-site/src` first.

```
cp -r infra/server/place /opt/primeos/
cp /opt/primeos/place/realtyos-place* /etc/systemd/system/
systemctl daemon-reload
systemctl start realtyos-place-update.service
systemctl enable --now realtyos-place.service realtyos-place-update.timer
curl -s -H 'X-Place-Address: 8.8.8.8' http://127.0.0.1:8091/place      # {"country": "US", "currency": "USD"}
```

Then put `infra/server/realtysaas.caddy` in place of the one Caddy uses, run `caddy validate` and reload Caddy. From any phone, `https://realtysaas.baza-boutique.com/place` must now name your own country.

Port 8091 taken? Change `PLACE_PORT` in the unit and the port in the Caddy file together.

After a change to `money.json`, or to the scripts: `systemctl restart realtyos-place`.

Tests, with made-up addresses: `python3 -B test_place.py`.
