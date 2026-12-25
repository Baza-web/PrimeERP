# The RealtyOS website

https://realtysaas.baza-boutique.com. Static pages, one 3D model on the front page, no tracking and nothing from other sites.

```
node build.mjs      writes every page in public/ from content/ (plain Node, nothing to install)
python3 check.py    the gate; the server runs it again before it publishes
npm run build       both
npm run bundle      only after changing src/*.js (place.js needs only a build): puts them in public/assets, then builds
npm run prices      only after changing a price or a rate: works out the other currencies, then builds
```

Never edit anything the build writes: `public/*.html`, `sitemap.xml`, `robots.txt`, `assets/place.js`, `content/included.json`, `content/prices.json`, `built.json`. Commit `public/` and `built.json` with every change: the gate stops a `public/` that does not match its content.
The server looks at the branch every ten minutes (`infra/server/site_publish.sh`) and publishes what passes. No release of the app is needed.

## Where the words are

| File | What it is |
| --- | --- |
| `content/features/<name>.json` | one page at `/features/<name>/` |
| `content/for/<name>.json` | one page for a kind of customer at `/for/<name>/` |
| `content/guides/<name>.json` | one guide at `/guides/<name>/` |
| `content/updates.json` | what's new |
| `content/money.json` | which country sees which currency, and the rates with their date. The only such table: the site, the gate and the server read it |
| `content/plans.json` | prices (USD, LKR, INR), people included, the four plans. **What each plan includes is in the app**: `apps/primeos/primeos/plans.json` |
| `content/journey.json`, `content/faq.json` | the front page's story and questions |

## Add a feature page

1. Read the code of the screen and of its controller. Write down only what it does today.
2. Copy the nearest file in `content/features/` to `content/features/<name>.json`. The file name is the address.
   - `includes`: keys from the app's `plans.json`. The page works out its own plans and price from them.
   - `group`: Sell, Collect, Build or Run. `order`: where it comes in the lists.
   - `title` up to 66 letters, `description` 70 to 165, both unlike any other page's.
   - `problem`, `steps`, `rules`, `faq` and `related` (names of other feature pages). `table`, `phone` and `next` may be left out. `next` is for what is being built, and says so.
3. Pictures: take screenshots of a site with made-up data at twice the size, put the PNGs in a folder and run `python3 shots.py <folder> <name>`. Use the name in `shot`, and say in `alt` what can be seen. The lists show a corner of it: if the top left is not the part that matters, add an `.at-<name>` line in `src/style.css`.
4. `npm run build`. The index, the foot of each page and the sitemap pick it up.

## Add a guide

`content/guides/<name>.json` with `date`, `name`, `title`, `description`, `headline`, `lead`, `sections` (each with `head`, `text` as a list of paragraphs, and `list` if you need one) and `related`. It must be useful to somebody who never buys RealtyOS. Give no legal or tax advice and no figures you cannot show the source of.

## Add an update

Put it first in `content/updates.json`: `date`, `title` (4 to 70 letters), `text` (20 to 240). One entry for each thing a customer would notice, once it is live.

## Prices

They come from the owner. In `content/plans.json` each plan has a monthly `price` and `extra_user` in USD, LKR and INR, and `users`. A year costs ten months. With `price: null` the page says "Price on request". AI Studio is only in Skyline, and the gate holds you to it.

USD is the main list. The other currencies are worked out from it by `prices.mjs`, with the rates in `content/money.json`, and rounded to a figure somebody would have chosen. The result is committed, so a price never moves by itself. To change a rate, change it and the date in `money.json` and run `npm run prices`.

Every page is written in USD: search engines, and browsers without scripts, see only that. `src/place.js` asks our own server at `/place` for the visitor's currency and changes the prices before they are shown. If there is no answer a second after the page is ready, USD stays. There is no switch on purpose. The service behind `/place` is in `infra/server/place`.

In a page, write a price with `figure('Street month')` in `build.mjs` (or `year`, `extra`). A price typed into a text would not follow the visitor, so the gate refuses it.

## Rules for the words

Write for somebody who runs a property business, in plain British English. Say only what is live today. Never name a client or show a client's data: the screens are of a made-up business and say so. No customers, ratings, savings, old prices or countdowns that are not real.

The gate stops client names (in pages, scripts, styles and file names), addresses and secrets, a price or a number of people that is not the plan's, prices and praise in descriptions, alt text and structured data, claims nobody can check, dead links, missing files, titles and descriptions, a page that disagrees with the plans, ratings in the structured data, a `public/` that is out of date, and a sitemap that is out of step.

The typeface is Mona Sans (SIL Open Font License, in `public/assets/fonts/`).
