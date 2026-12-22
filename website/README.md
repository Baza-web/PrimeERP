# The RealtyOS website

https://realtysaas.baza-boutique.com. A static page with one 3D model.

- `content/*.json`: every word that changes. `plans.json` (plans and prices), `floors.json` (what the product does), `updates.json` (what's new), `faq.json`.
- `node build.mjs` writes `public/index.html` from it. Needs nothing but Node.
- `python3 check.py` is the gate: no client names, no prices that are not in `plans.json`, no praise or numbers from nowhere, no missing files. The server runs it again before it publishes.
- `src/scene.js` and `src/main.js` are bundled into `public/assets` with `npm install && npm run bundle`, only when they change.

The server looks at the branch every ten minutes (`infra/server/site_publish.sh`) and publishes what passes. No release of the app is needed.

**Rules for the words.** Write for somebody who runs a property business. Say only what is live today. Never name a client or show a client's data: the screens are of a made-up business and say so. A price comes from the owner or is not there.
