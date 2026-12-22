# Decisions log — defaults taken without business sign-off

PRIME OS is being completed without stopping for approval on each open question. Where the
business has not confirmed a rule, the safer, more conservative option was built, and it is
recorded here so it can be confirmed or changed before go-live. Each entry says what was chosen,
why, and where to change it.

Nothing in this list invents business data: no prices, rates, thresholds, targets or people were
made up. Where a number is needed (for example a discount approval limit), the system ships with
none configured and behaves as "not allowed" until the business sets it.

## Access and visibility

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| A1 | Who sees which company's data? | A user with Company restrictions (set in the Admin Panel) sees only those companies everywhere. A user with **no** restrictions sees every company. | Matches how Frappe User Permissions work, and how the Admin Panel was specified. | Admin Panel → Company access. To make "no rows" mean "no access" instead, change `access.allowed_companies`. |
| A2 | Who may open the Executive Dashboard and Group Performance Report? | Any staff login, limited to their own companies. | No list of "executive" roles has been confirmed. Company scoping already stops cross-company exposure. | Add a role check at the top of `dashboard.executive_summary` / `group_performance_report`. |
| A3 | Records with no company (a Lead entered without one, a group-wide Payment Plan Template) | Visible only to unrestricted users, except group-wide templates, which everyone may use. | A restricted user should not see records that cannot be shown to belong to their company. | `crm_report.py`, `access.set_derived_company(allow_blank=...)`. |
| A4 | Must a Contract belong to a company? | Yes, Company is mandatory on Contract. | Without it a contract cannot be scoped to a company at all. | Custom Field `Contract.company` (`create_doctypes_legal.py`). |
| A5 | Which action buttons does a user see? | Only those their ERPNext role permissions allow. | The standard ERPNext role model is the only confirmed one. Example: only Sales User / Sales Master Manager can create Customers, so only they see New Customer and Convert to Customer. | Role Permission Manager in the Desk, or assign roles in the Admin Panel. |
| A6 | Can a restricted user save a record into a company they are not assigned to, by any route? | No. Every save of every record type is checked after the system has filled in the company, and refused if that company is outside the user's own. Background jobs and Administrator are not affected. | Company isolation should not depend on each screen remembering to check. | `access.guard_company_scope` (hooked in `hooks.py`). |

## Sales

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| S1 | Who can approve discounts, and up to what percentage? | Nobody, until a Discount Approval Threshold is created for a role. | `BRD.md` item 4: zero discount authority until thresholds are set. No threshold values have been confirmed, so none were invented. | Desk → Discount Approval Threshold. |
| S2 | Can a unit be sold below its list price? | Not by lowering the sale price. The sale price must be at least the list price; any reduction is entered as a discount, which needs approval. A unit with no list price cannot be sold. | Otherwise the discount approval rule could be avoided by typing a lower price. | `sales_agreement.validate`. |
| S3 | Does an approved quotation's discount carry to the agreement? | Yes, when the agreement is for the same unit and customer and its net price is not lower than the approved quotation's. Anything lower needs approval again. | An approval is for a specific deal at a specific price. | `sales_agreement._within_approved_quotation`. |
| S4 | What happens to an approval if the quotation is changed? | It is void: changing the customer, unit, price or discount sends the quotation back to "Pending Approval". | The approver agreed to the earlier figures. | `property_quotation.APPROVED_FOR`. |
| S5 | Can a unit's list price be changed while it is reserved or sold? | No. The price can be changed only while the unit is Available. | The price the customer reserved at should not move under them, and a lower price would weaken S2. | `property_unit.validate_status_is_not_reversed`. |
| S6 | Can a unit's status be edited directly? | No. It changes only when the unit is reserved, released, sold or handed over. | The status must always match the reservation and agreement behind it. | Same place. |
| S7 | How many agreements per reservation? | One (a cancelled agreement does not count). | A reservation is for one sale. | `sales_agreement.validate`. |
| S8 | Can a reservation be cancelled while an agreement is being drafted on it? | No. Discard the draft first (there is a Discard button). | Otherwise the draft would be left pointing at a released unit. | `reservation._release`. |
| S9 | Can a payment plan be created without a template? | No. A template must be chosen; the plan can be adjusted afterwards in Payment Plans. | A plan with no installments cannot be saved. | `sales_agreement.create_payment_plan`. |

## Collections

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| C1 | Can a paid installment be edited? | No. Once a payment is recorded against an installment, its amount, due date and basis are locked. | A paid row is a financial record. | `sale_payment_plan.protect_paid_rows`. |

## Operations

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| O1 | Background jobs (overdue alerts) | Built and tested, but the scheduler is switched off on the development site. | It must be switched on deliberately in production. | `bench --site <site> enable-scheduler` (see the deployment runbook). |

## Studio and Prime Marina

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| P1 | Which company owns Prime Marina? | Prime Melwa (Pvt) Ltd, project name "Prime Marina". | It is the group company with no trading yet; change when the real owner is confirmed. | `property/sample_marina.py` (COMPANY, PROJECT_NAME). |
| P2 | Is the Prime Marina inventory real? | No. 224 homes, 6 unit types and all prices are sample data, flagged `is_sample_data` and labelled "Sample data" on screen. All homes Available, as asked. | The user will load the real figures later; `sample_marina.remove()` clears the sample homes (refused while any has sales paperwork). | `property/sample_marina.py`. |
| P3 | How are sample prices set? | A USD price per ft² by type, plus a small rise per floor, converted to LKR at the latest stored USD→LKR rate in Currency Exchange. | No market data was invented beyond the stated mock; the rate used is a recorded one. | `sample_marina.TYPES`, `price()`. |
| P4 | Duplex floor number | A duplex is stored on its lower floor (19, 21, 23, 25) and shown as "Levels 19–20". | One unit, one floor number; the Studio draws it two storeys tall. | `sample_marina.layout`, `Studio.vue`. |
| P5 | Who may ask for interior customisation? | Duplexes and penthouses only (from the unit type's residence class), and only a buyer with signed agreements for 2 or more homes in the same project and company, this one included. An open reservation does not count. | Counting reservations let the rule be met with a reservation cancelled right after signing. | `sales_agreement._check_customisation`. |
| P6 | What if the other home's agreement is cancelled later? | Refused while a signed customised agreement depends on it: cancel or amend the customised one first. | Keeps every signed customisation backed by a second purchase. | `sales_agreement._check_customisation_still_earned`. |
| P7 | Can a reservation's customer be changed? | No, nor its company. | Agreements and the two-homes rule rely on whose reservation it is. | `reservation.validate`. |
| P8 | AI-generated pictures and films | Stored as public files (they show no private data), flagged `ai_generated`, and labelled "AI concept visual" wherever shown, including the client view. | A client must never take a concept visual for the real building. | `studio.add_media`, `unit_type.get_client_view`, `Studio.vue`. |
| P9 | Which exchange rate does the Studio use? | The latest recorded rate dated today or earlier (newest entry on a tie); nothing is fetched or guessed, and the rate's date is shown. | Prices shown to clients must trace to a recorded rate. | `studio._usd_rate`. |
| P10 | Which currencies can Studio prices be shown in? | LKR (the price as set), USD, INR, CAD, NZD and AUD, as asked. The buyer's choice is remembered on that device. | A converted price is an indication; the agreement is in the project's currency, and the screen says so. | `studio.DISPLAY_CURRENCIES`, `Studio.vue`. |
| P11 | What if a currency has no recorded rate? | Its chip is greyed out ("No CAD rate recorded yet"); no rate is guessed or fetched when the page is viewed. | Prices shown to buyers must trace to a recorded rate. | `studio._rate_into`. |
| P12 | How does a buyer go from the tower into one home? | Each home type can carry a cutaway (the home from above, roof lifted off) whose room pins open that type's room photos, views, 360° views or film, and optionally a fly-in film that lands on the cutaway. The film plays once per visit and never with reduced motion. Pins are kept as % of the picture, so they stay on their rooms at any screen size; only people who may edit the home type can move them. | The reference reel the user sent (choose floor, cutaway, walk into rooms); reuses the Plan Document rows and their `hotspots` column instead of a new table. | `studio.save_room_pins`, `CutawayViewer.vue`. |
| P13 | How does PRIME OS work on a phone? | Mobile first. Below 1024px a tab bar under the thumb holds Home, Studio, CRM, Sales and Menu (Menu opens the full drawer, so every screen stays one tap from the bar). The top bar keeps the page title and puts the company picker under it. Under 640px every table is shown as one card per row, labelled from its own header. Touch targets are 44px on touch screens, fields are 16px so iOS does not zoom, and nothing sits under the notch or home bar. On a small cutaway the room pins become numbered dots that match the numbered room list. | Site staff and sales agents use the system on phones as much as at a desk; one layout per screen, adapted by CSS, rather than separate phone screens, so the two never drift apart. | `AppShell.vue`, `index.css` (Mobile first), `tableLabels.ts`. |
| P14 | How does a buyer see a whole floor? | A project can carry a **Floor Cutaway** (the floor from above, for a range of floors) with one pin per home position. Choosing a level shows it, pins coloured by each home's live status (Available, Reserved, Sold, Handed over) and numbered; tapping one opens that home. Pins name a position on the floor, not a unit, so one picture serves every floor it covers. | One picture per floor plate, not per floor; the status is never baked into the picture. | `studio.save_home_pins`, `Studio.vue` (`floorPins`). |
| P15 | Day and night views | A cutaway or floor cutaway may carry a night version of the same view; a day/night slider blends the two. Night views must be files of the same record, like every Studio file. | The reels asked for it; a blend needs the same framing, so it is a second file on the same row, not a new row. | `studio.set_night_view`, `CutawayViewer.vue`. |
| P16 | Chapters (Rooftop, Arrival, …) | A project photo may name a chapter; each chapter becomes a tab with a full-width picture and a card strip. Photos without a chapter stay in the Gallery. | Lets a sales team tell the project as a story without a new screen per amenity. | `Plan Document.chapter`, `Studio.vue`. |
| P17 | The 360° compass | 360° views show a compass (degrees turned from where the view opens). True north is not stored, so it is not claimed. | No bearing data exists; a heading from the start point is honest. | `PanoViewer.vue`. |
| P18 | What does a new company's site get on install? | Every PRIME OS role, custom field and permission is created by the app itself (install hook plus fixtures), so a new tenant site matches the first one without hand setup. Checked against a fresh site: only ERPNext test roles and other countries' regional fields differ. | Needed for one-site-per-company SaaS. | `hooks.py` (fixtures, after_install), `install.py`. |
| P19 | Where does a project's timeline live? | On the existing **Construction Milestone** records (one per stage, with % done, target date and completion date), not a new record. Shown in the Studio (Progress tab, "Built %" on the opening and project cards) and on the Projects screen (Built column and timeline). | One source of truth: the same milestones already drive milestone-based instalment due dates and overdue alerts. | `construction/timeline.py`, `ProjectTimeline.vue`. |
| P20 | How is a project's overall % worked out? | Each stage may carry its share of the project (%). When every stage has one, overall = the weighted average of the stages' progress; otherwise every stage counts equally. A completed stage always counts as 100%. | A tower's structure is a bigger part of the work than landscaping; equal counting stays as the fallback so a half-filled programme still gives a number. | `timeline.timeline`. |
| P21 | Who sees the timeline? | Anyone who may read the project (Projects screen) and anyone with Studio access to the project's inventory (sales staff show buyers how far the building has got), within their companies. | Progress is what a buyer asks first; it is not financial data. | `timeline.project_timeline`, `studio.building`. |
| P22 | Prime Marina's programme | Nine sample stages from piling (done March 2025) to handover (June 2028), 53% built as of December 2026, each flagged `is_sample_data` and labelled "Sample data". Two finished stages show as finished after their target, as real programmes do. Sample stages never raise overdue alerts or count in the Group Performance report. A sample stage that staff update (name, status, %, share or dates) becomes real: the label goes and it is no longer removed with the sample. The rest are removed with the sample homes unless a payment plan depends on one. The "% built" figure is rounded down, so a project shows 100% only when every stage is done. | Asked for: mock it now, the real programme replaces it. | `sample_marina.MILESTONES`. |

## Deployment

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| D1 | Where does PRIME OS run? | https://primeos.baza-boutique.com on the group's Hostinger VPS, beside the existing sites (left untouched). | The user asked for this address on their own server. | `DEPLOYMENT.md`. |
| D2 | Which data went live? | A copy of the development site, so the screens look the same: the sample Prime Marina, the organisation setup and the test records. The development sign-ins were reset: Administrator got a new password, given to the user privately; the screenshot test account was disabled. | Nothing real is in the system yet; real data replaces the samples later. | Admin Panel. |
| D3 | Background jobs on the live site | Switched on (daily rate sync, overdue alerts). | They are needed in production (see O1). | `bench --site primeos.baza-boutique.com disable-scheduler`. |
| D4 | Database version | MariaDB 10.6, the version Frappe 15 is tested on (the current `frappe_docker` default is 11.8, made for Frappe 16). | Avoids untested behaviour on a newer server. | `/opt/primeos/docker-compose.yml` on the VPS. |
