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
| S10 | What happens when a reservation passes its expiry date? | It becomes Expired by itself the next night and the home is Available again, unless an agreement has been drawn up on it. The reservation's day itself still counts. | Homes stayed held for ever by reservations nobody cancelled. | `reservation.expire_lapsed` (daily, in `hooks.py`). |
| S11 | An instalment due "when a stage is finished": what if the stage moves? | The due dates of the instalments not yet paid in full move with it, at once. One paid in full keeps its date. | The date was set once, when the plan was made, and never followed the building. | `payment_plan_utils.move_milestone_due_dates`. |

## Collections

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| C1 | Can a paid installment be edited? | No. Once a payment is recorded against an installment, its amount, due date and basis are locked. | A paid row is a financial record. | `sale_payment_plan.protect_paid_rows`. |

## Operations

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| O1 | Background jobs (overdue alerts) | Built and tested, but the scheduler is switched off on the development site. | It must be switched on deliberately in production. | `bench --site <site> enable-scheduler` (see the deployment runbook). |
| O2 | Which roles feed data into Projects, Engineering, Procurement and Inventory? | ERPNext gives its own doctypes to its own roles only, so PRIME OS's roles get a row each. Each (doctype, role) pair is granted once, on install or the first update after it is added, and remembered: a row an administrator later changes, narrows or deletes is never put back. **Project**: Project Manager creates and edits; Finance Manager, Group CFO, Group CEO, Land Manager, Quantity Surveyor, Procurement Officer, Inventory Controller and Site Engineer read. **Purchase Order**: Procurement Officer creates and submits; Project Manager, Finance Manager and Group CFO read. **Supplier**: Procurement Officer creates (and reads Supplier Group to pick one). **Item** and **Warehouse**: Inventory Controller creates (and reads Item Group and UOM); Procurement Officer reads. **BOQ**: Quantity Surveyor and Project Manager prepare; Finance Manager, Group CFO, Group CEO and Site Engineer read. **Customer** and **Lead**: Sales Executive creates and edits (ERPNext gives these to its own Sales User only, so a Sales Executive could not see a lead or pick a customer). **Pick only** (the role can choose the record in a form, not open or list it): Customer for Customer Service Officer, Project Manager and Legal Officer; Supplier for Project Manager, Site Engineer and Legal Officer; Project for Sales Executive and Sales Manager; Issue Priority and Issue Type for Customer Service Officer; Sales Agreement and Property Unit for Project Manager; Property Unit for Customer Service Officer; Construction Milestone for Sales Executive and Sales Manager. None of these rows gives export, delete, cancel or amend. All are still limited to the user's companies. | Without it a Project Manager could not register a project and the procurement and stores roles could do nothing. The smallest grant that lets each role do its own job. | `install.ERPNEXT_ACCESS`, `boq.json`. |
| O3 | Finance approves budgets and bills of quantities. Does it also edit them? | No. Finance reads the project and the bill, and its decision is written by server actions (`project_budget.set_budget_status`, `BOQ.approve`) that check the role, work on the stored record under a lock, and refuse a budget or bill whose total is no longer the one the approver was shown. **Budget**, from the buttons, one step at a time: Draft → Submitted for Approval → Approved or Rejected; a submitted budget can be withdrawn to Draft; Approved → Rejected (reopen); Rejected → Draft or submitted again. Approving, rejecting what was submitted and reopening need a finance role however the project is saved (buttons, desk form or a direct call), so the team cannot undo an approval by saving the project. Whoever asks for approval cannot give it unless they also hold a finance role. Who approved and when cannot be edited afterwards. **Bill**: finance approves; an approved bill is reopened by finance or by whoever may edit it (reopening only allows changes, which need a new approval); its project cannot be changed while approved. A bill always takes its project's company. | Approving is not editing: giving finance write access to every project to tick one field would be far wider than the job. | `project_budget.py`, `boq.py`. |
| O4 | What does "New order" make? | A draft Purchase Order in ERPNext (supplier, company, required-by date, project, store, items with quantity and rate). "Submit order" places it. Taxes, price lists and multi-currency follow ERPNext's defaults for the company and supplier. Items and suppliers are shared by every company on the site, as ERPNext keeps them. | The fewest fields that make a valid order; the rest stays ERPNext's. A draft first, because a submitted order cannot be edited. | `Procurement.vue`. |

## Studio and Prime Marina

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| P1 | Which company owns Prime Marina? | Prime Melwa (Pvt) Ltd, project name "Prime Marina". | It is the group company with no trading yet; change when the real owner is confirmed. | `property/sample_marina.py` (COMPANY, PROJECT_NAME). |
| P2 | Is the Prime Marina inventory real? | Since 23 December 2026, yes: see D41. Before that, no. 448 homes in four wings (A to D; the sample began with 224 in two, and the client then said the building has four), 6 unit types and all prices are sample data, flagged `is_sample_data` and labelled "Sample data" on screen. All homes Available, as asked. | The user will load the real figures later; `sample_marina.remove()` clears the sample homes (refused while any has sales paperwork). | `property/sample_marina.py`. |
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
| P23 | Who updates construction progress? | Site Engineers add stages, update their %, mark them complete and file site progress reports, for their own companies' projects only (Company user permission). Project Managers and System Managers as before, and only they may delete. Projects Users may read stages and reports. A Site Engineer can also see (not change) the Projects of their companies, which ERPNext gives only to its own project roles: `install.let_site_engineers_see_projects` adds the rule with Frappe's helper, which first copies ERPNext's standard Project permissions. Completing a stage can set the due dates of customer installments tied to it, so the date is the user's local date, a stage's % stays within 0 to 100, a report's "submitted by" is whoever filed it, and only the sample loader can mark a stage as sample. "Complete" records today's date and 100%; a completed stage cannot be reopened (a correction goes in its notes). | The person on site is the one who knows; deletion stays with managers so the record of progress is kept. | Construction Milestone and Site Progress Report permissions, `Construction.vue`. |
| P24 | How should the Studio draw a building so it matches the project? | Still from the inventory (one block per home, coloured by status), now with the structure seen in the project's pictures, in plain glass and concrete: a ground-floor podium when the homes start at level 1; where the towers are named "Wing …" they are one building, each wing one home deep with a corridor behind, joined at a glass lift core (two wings or four make a U open to the front, as the client described the building: with four, the middle two run out from the core and the first and last come forward; any other number stand in a line); a roof deck with pool and palms when the project has rooftop or pool photos. A larger home is drawn wider. Towers not named wings stand apart, two rows deep, as before. | The client asked for the diagram to match the real building; the floor pictures show six homes in a row with the lift core between the wings. Deriving the form from data already held avoids a new setting; a project that needs another form gets a field later. | `Building3D.vue`, `Studio.vue`. |
| P25 | The client asked for some homes shown sold and reserved as a mock. | `sample_marina.mock_sales` marks a fixed set of the sample homes: 182 Sold, 53 Reserved, 213 Available across the four wings, more sold on the lower floors, one penthouse sold and one reserved. Status only: no customer, reservation, agreement or payment is invented, so Sales, Collections and Finance stay empty; the Executive Dashboard's unit counts do follow the statuses. Only sample homes that are Available with no sales record are touched; `clear_mock_sales` puts them back and `remove` deletes them with the sample. A mock Reserved or Sold home cannot be reserved, repriced or have its status edited until cleared, so `clear_mock_sales` is run (a bench command) before the real details go in; it clears a mock home even if a visit or service issue was logged on it. The mock is asked for each time the sample is loaded (`create(mock=1)`), so a later top-up never puts it back. | The client wants to see the system working before entering real details; inventing customers and money would put false figures into the accounts. | `sample_marina.py`. |
| P26 | How does a buyer choose a floor on the building itself? | A project photo of the building can carry **floor areas**: each face of a tower or wing marked by its four corners, with the floors it holds. The Studio then opens the project on that photo ("Building" tab); pointing at the facade lights one level and shows how many homes are free, and a click opens that level. On a phone a tap chooses a level, arrows step up or down, and "Open" opens it (one storey is too thin for a finger). The coloured diagram stays one tab away as "Availability". Levels are spaced evenly up each face. Prime Marina's sample photo has one area for each of its four wings. It is a concept visual that shows fewer storeys than the 27 in the sample inventory, so its bands are approximate until the real elevation and inventory are entered. Areas are set by `studio.save_floor_areas` (people who may edit the project); a drag-the-corners editor on screen is still to build. Keyboard users choose a level from the Levels list beside the picture. | The client asked for the real building, not blocks, with the wanted floor clickable. Storing corners on the existing photo row avoids a new table and works for any building and any photo. | `BuildingPicture.vue`, `studio.save_floor_areas`, `sample_marina.FACADE`. |
| P27 | What happens on the picture when a floor is chosen? | The picture **opens at that floor**: it parts on the level's line, the building above lifts and the building below drops (both stay in view, tilted back like a book's covers), and the level shows between them: its cutaway picture where it has one, otherwise the drawn plan. "Whole building" (a button on the level, a button in the bar, or a tap on either part of the building) closes it again. Up and down in the bar move one level without closing. The full-size cutaway is still the "Level N" tab. | The client asked for this from a reference recording: the floor opens out of the building, and going back shows the whole building. | `BuildingPicture.vue` (`split`), `Studio.vue`. |
| P28 | What stands in for a level's floor plan until the architect's drawings are loaded? | A **sample floor plan drawn by the system** in place of the coloured blocks: each wing as two rows of homes either side of a corridor with lifts and stairs, each home as wide as its share of the floor area, its rooms laid out from the bedrooms of its type (living, kitchen, entrance, bedrooms, bathrooms, balcony). The home's live status is a tint and a numbered pin. Every wing is marked "Sample layout" and the panel says it is not the architect's plan and not to scale. An uploaded Floor Plan document still shows above it. | The client asked for a real-looking plan as a mock now, real drawings later. Rooms are derived from data we hold (bedrooms, size); nothing is presented as the architect's design. | `FloorPlate.vue`; upload a Floor Plan in Manage media. |
| P29 | The client asked for night views of the four floor pictures "for now". | Made from the day pictures by grading (rooms lit warm, outside walls in moonlight, lamps glowing), at no generation cost, and loaded by the sample loader (`FLOOR_NIGHT`). They carry the same "AI concept visual" label as the day pictures they come from. | Generating new pictures needs the client's approval of the credits each time; a graded picture serves the day and night slider until then. | Manage media: "Add night view" replaces one; `sample_marina.FLOOR_NIGHT`. |
| P30 | The client said each wing has homes on both sides of the corridor (one side the marina, the other the city). Which homes are on which side? | By place on the floor: the **first half** of a wing's homes on a level are on the court side (the water), the rest on the outer side (the city), counted back along the corridor. The 3D building, the drawn floor plan and the sample views all use this one rule. | The inventory has no "side" field and the sample codes run 01–06; one rule keeps the three drawings in step. When the real layouts arrive, a side per home can replace it. | `Building3D.vue` `sides()`, `FloorPlate.vue`, `sample_marina.view_of`. |
| P31 | How is a home's view recorded? | A free-text **View** on Property Unit ("Marina view", "City view"); empty means not said, and nothing is shown. The sample sets it for its 448 homes by side, the same in every wing: the court side is "Marina view", the outer side "City view" (see P36). | Free text because each project names its own views (lake, park, golf). Sample values are the client's description, not survey data. | `property_unit.json`, `sample_marina.set_views`. |
| P32 | What is the Walkthrough? | A film assembled in the browser from media already on the project and the home's type, in a fixed order (building → level → the picture opens → floor → home → rooms → view → film → end card). A part with no picture is left out; nothing is generated. | The client asked for one continuous journey from the whole building into the chosen home. Using existing media costs no credits and stays true to what was approved. | `HomeJourney.vue`, `Studio.vue` `journey`. |
| O5 | Who sets a sales agent's commission? | Sales Manager. Sales Executive reads the agents and their rates but no longer creates or edits them: an executive is usually an agent, and the first tier's rate is what their commission is worked out from. | Nobody should set their own commission. | `sales_agent.json`. |
| O6 | What happens when two people edit the same record? | The second save is refused with "Someone else has changed this since you opened it", and nothing is written. Forms send the time the record was last saved when they loaded it (`forms.save_changes`). | Lines (snag list, commission tiers, budget lines) are saved as a whole, so the later save used to wipe the earlier person's lines without a word. | `forms.py`, `DocForm.vue`. |
| O7 | When does a sample home stop being sample data? | When a person changes its price, size, type or view. The "Sample data" label goes and nothing that tidies sample data touches the home again. Mock sales statuses do not count. | The figure is then the client's own. | `property_unit.py`. |
| O8 | Who records a customer's payment, and how? | Finance Officer, Finance Manager and Group CFO (and ERPNext's own Accounts User / Accounts Manager), from Collections → Pending / Overdue → "Receive payment". It posts a real ERPNext Payment Entry at once, tied to the instalment. A part payment is fine; more than the instalment has left is refused. The finance roles read Payment Entries but are not given ERPNext's general right to make them (that would also cover supplier payments and transfers): this one action is done for them. Sales staff cannot record money. | The books and the plan cannot disagree, and the person selling is not the person saying the money arrived. | `collections.py`. |
| O9 | What counts as paid on an instalment? | The sum of the submitted receipts recorded against it, from this plan's customer to this plan's company, worked out again whenever one is submitted or cancelled. The tie between a receipt and an instalment is set only by PRIME OS: a Payment Entry saved with it any other way is refused. An amended receipt keeps its tie and is counted (and capped) when submitted. | An instalment cannot be marked paid by a receipt that was not received for it. | `collections.py`, `sale_payment_plan.py`. |
| O10 | Receipts in a foreign currency? | Not from Collections yet: refused with a message, and posted by the accounts team. Plans are in the company's currency. | Safe default until the client says how foreign receipts should be matched (rate on the day, or the amount agreed). | `collections.py`. |
| O11 | Where does a way of paying go? | To the account set on the Mode of Payment for that company; else the company's default cash account (cash) or default bank account (others). With none, the receipt is refused with a message saying what to set. A site with no ways of paying at all gets Cash, Bank Transfer and Cheque. | A tenant site set up by script has none, and a receipt needs one. | `collections.py`, `install.py`. |
| O12 | Who records that a contract is signed, and what does that do? | The Legal Officer, from the Legal screen: the name of the person who signed for the other party and the day (judged by the site's calendar, never a day that has not come). Recording it also submits the contract, in one step, because ERPNext only keeps a contract's status up to date (Active while its dates run, Inactive after) once it is signed and submitted. So the Legal Officer now has `submit` on Contract; cancelling, amending and deleting stay with the managers ERPNext gives them to. A contract written here is saved unsigned and its dates can be changed until then. Being allowed to submit also lets a person save the fields ERPNext leaves open on a submitted contract, so a recorded signature (signed, by whom, when) is locked for everyone who may not cancel the contract. A contract submitted in ERPNext's own screens before it was signed can still have its signature recorded here. Known limit: a legal officer who is also set up as an employee with ERPNext's "create user permission" ticked sees only their own employee record, so cannot pick another employee as a party; untick it on their employee record. | A contract that could be written but never become Active was half a feature. Signing is the legal team's own work. | `prime_os/legal.py` (`sign_contract`, `check_signature` on Contract's `validate` and `before_update_after_submit`), `fixtures/custom_docperm.json`, `pages/Legal.vue`; tests `prime_os/test_legal.py`. |
| O13 | What can be done with employees from PRIME OS? | Add an employee and edit the basics (name, gender, dates, department, job title, mobile, status and last working day), for ERPNext's own HR roles (HR User, HR Manager), which already may. The directory lists everyone who has not left, with a label on those who are inactive or suspended, so they can be set back; the headcount counts active employees only. Leave requests, attendance and payroll are still entered in ERPNext's own screens. A contract's other party may be an employee, so the Legal Officer may pick one (select only: no access to the employee records). | The HR screen showed a directory with no way to add to it. Leave needs allocations and approvers set up first; that is its own piece of work. | `pages/HR.vue`; `install.ERPNEXT_ACCESS`. |
| P36 | Are the four wings of Prime Marina the same? | Yes (the client: "All 4 wings have same apartment structures. And sizes and inventory"). Every wing has the same 112 homes at the same places: the same type, size, view from each side (court side "Marina view", outer side "City view") and list price. An earlier sample gave wings B to D a 2–4% premium and wings A and D a "Sea view"; both were inventions and are gone. Sample homes already made are brought in line once, when a site is updated (patch `same_wings_in_sample`): wing A's price is taken; a home held by a real reservation keeps its price; a home a person has edited is no longer sample data and is left alone. Only what is sold differs from wing to wing. | The client's description of the building. Real prices and views replace the sample when the client's figures arrive. | `sample_marina.py` (`view_of`, `price`, `same_in_every_wing`). |
| P34 | On a phone, what does a tap on the building do? | It opens the level under the finger; the home is then chosen on that level's floor plan. With a mouse, where the hint names the home under the pointer, an available home opens straight away. | A finger covers several homes at once on a 448-home building. | `Building3D.vue` `onUp`. |
| P35 | A type's "view" picture and a home's own view can differ (a marina panorama on a city-side home). | Pictures of the view belong to the home's type, so they are captioned "a view from this type of home" and never with this home's own view. The home's own view is said in words on its card. Likewise the walkthrough shows the level's picture without pointing at a home while that picture shows one row of homes and the level has two. | Nothing shown may claim more than the data says. | `HomeJourney.vue`, `Studio.vue` `journey`. |
| P33 | The floor pictures show one row of homes, but the building has two. | Left as they are and still labelled "AI concept visual"; the drawn floor plan (both rows, with each side's view) is the accurate one. New renders are proposed to the client with a credit estimate. | Standing rule: no generation without the client's approval. | `sample_marina.FLOOR_CUTAWAYS`. |

## Deployment

| # | Question | Default taken | Why | Where to change |
|---|----------|---------------|-----|-----------------|
| D1 | Where does PRIME OS run? | https://primeos.baza-boutique.com on the group's Hostinger VPS, beside the existing sites (left untouched). | The user asked for this address on their own server. | `DEPLOYMENT.md`. |
| D2 | Which data went live? | A copy of the development site, so the screens look the same: the sample Prime Marina, the organisation setup and the test records. The development sign-ins were reset: Administrator got a new password, given to the user privately; the screenshot test account was disabled. | Nothing real is in the system yet; real data replaces the samples later. | Admin Panel. |
| D3 | Background jobs on the live site | Switched on (daily rate sync, overdue alerts). | They are needed in production (see O1). | `bench --site primeos.baza-boutique.com disable-scheduler`. |
| D4 | Database version | MariaDB 10.6, the version Frappe 15 is tested on (the current `frappe_docker` default is 11.8, made for Frappe 16). | Avoids untested behaviour on a newer server. | `/opt/primeos/docker-compose.yml` on the VPS. |
| D5 | How is a second business (tenant) kept apart? | **One site per business**: its own database and files on the same server and code, at its own address (`<name>.baza-boutique.com`). Nothing is shared between sites; a login of one does not exist on another. The web front now routes by the address asked for. | The client asked for 100% isolation for each company the system is sold to. Separate databases give that without any filter to get wrong. | `DEPLOYMENT.md`, "Tenants". |
| D6 | Prime Holdings | Site `primeholdings.baza-boutique.com`, company "Prime Holdings" (Sri Lanka, LKR, calendar financial year), empty of data. Five **owner** accounts as the client listed them, each holding every role with no company restriction. Their passwords were set as the client gave them, although the site's own strength rule would refuse them; they are not written anywhere in this repository. | The client's instruction. Weak passwords are the client's choice for a first sign-in; owners should change them. | Admin Panel on that site; `tenant_setup.add_owner`. |
| D6a | Which site is Prime's? | The owner's instruction (2026-12-22): the system that was built, with its data, is the first tenant, and Prime's five owners sign in to it. So `primeos.baza-boutique.com` is Prime's site, not a demonstration: the five `@prime.lk` owners were added to it as owners (every role, no company restriction), with `basith@realtyos.com` as the product owner's own account. `primeholdings.baza-boutique.com` stays as it is (empty, its own five accounts) until the owner says whether to keep it as a spare, point its address at Prime's site, or remove it. | The owner built on this site as tenant one. | Accounts made with `tenant_setup.add_owner`; nothing was moved or deleted. |
| D6b | Baza Realty Group, the second business | The owner's instruction (2026-12-22): the next tenant is Baza Realty Group. A new site `bazarealty.baza-boutique.com` with its own database, company "Baza Realty Group" (abbreviation BRG, Sri Lanka, LKR), empty of data. One owner account so far, `basith@realtyos.com`, with the password the owner gave (not written in this repo). A fresh site was made rather than renaming the empty `primeholdings` one: a site's address and its company's abbreviation are awkward to change afterwards. `primeholdings.baza-boutique.com` is left untouched until the owner says to remove it. | Each business has a site and a database of its own; nothing is shared with Prime. | Made on the server with `tenant_new.sh`, then `tenant_setup.complete_setup` and `add_owner`; DNS record and web-server entry added by hand. |
| D6c | How does a person know whose system they are signing in to? | Every site keeps its business name and shows it on its sign-in page, in its menu and in the message when a sign-in is refused. A site set up for one company takes that company's name. Prime's site is named "Prime Group" by hand and lists its five companies on the sign-in page; another business's site lists none. The name can be read by someone who is not signed in, as a sign-in page must; nothing else about the site is told. | The owner tried Prime's logins on the wrong site and was only told the password was wrong. The sign-in pages of all businesses looked the same and all said "Prime Group". | `prime_os/branding.py`, patch `keep_business_name`, `tenant_setup.complete_setup`; `Login.vue`, `AppShell.vue`. |
| D7 | The Platform console: where the list of businesses lives and who sets a site up. | The list is a `Tenant` record on a separate platform site (`site_config` `primeos_platform`), run only by the `Platform Admin` role. No role is given the `Tenant` document itself: it is read and changed only through the console's own calls (which check for a platform admin) and by the server's job, so the console's rules cannot be stepped round with the general document calls or the Desk. The role is made only on the platform site and is never among an owner's roles. The console only writes down what is wanted. A root job on the server (`infra/server/tenant_provision.py`, once a minute) makes the site, its company and owners, adds the web server's entry once the address points to the server, and reports back. Suspending puts the site in maintenance mode; nothing is deleted from the console. The server's job asks a site through `saas_platform/run_job.py` with everything on standard input, so no link or password is on a command line or in `bench.log`. It never removes a site it did not itself start making for that request (markers in `/opt/primeos/tenants`), never one with a business in it, and deletes nothing: a half-made site is set aside under `archived/sites`. | The web application never runs a command and never holds the database root password, so a fault in the web application cannot drop or read another business's database by itself. That is not the same as "the console cannot reach a business's data": a Platform Admin can, through the owners it adds (see D11). A business's own site answers "no" to every console call and cannot hold a `Tenant` at all. | `primeos/saas_platform/`, `infra/server/`. |
| D8 | How a new owner gets a password when a business is opened from the console. | No password is chosen for them. The site makes a set-password link (it works for 7 days). The link is kept on the platform site, in plain text, and shown on the business's card to every platform admin until the owner has used it (the business's site says its reset key is spent; checked hourly) or it has run out; a fresh one can be asked for, which ends the old one. So until then it is also in the platform site's backups. A request that is withdrawn is deleted for good, with no copy in `Deleted Document`. The 7 days are the site's own setting, so its forgotten-password links last as long. | The server has no outgoing email yet, and a password typed into the console would be seen and stored by the platform. A link kept until used is the smaller exposure of the two, and is why the platform site must be kept to platform admins. | `tenant_setup.setup`, `LINK_DAYS`; switch to emailed invitations when email is set up. |
| D9 | DNS for a new business's address. | Not automatic yet: each address needs an A record to the server, added by hand; the console shows "Waiting for address" with the record to add, and goes live by itself once it resolves. | A wildcard record (`*.baza-boutique.com`) would make it automatic but changes how every unused name on the client's domain behaves; left for the client to choose. | Add the wildcard record once; nothing else changes. |
| D10 | Withdrawing a request after the server has made its site (a failure part way, or a wrongly typed address that never arrives). | The request is taken off the list; the empty site stays on the server and is removed there by hand (`bench drop-site`, which takes a backup, then delete its marker files). Until then the same address is refused: each request has its own id and the server will not take an earlier request's site for a new one. | Nothing on the server is ever deleted because of a click in a web page, and a new business can never inherit an old site with its owner accounts. | `api.withdraw`, `tenant_provision.next_step`; `DEPLOYMENT.md`, "Platform console". |
| D11 | What can a Platform Admin do to a business? | **Everything, in effect.** A Platform Admin can add an owner to any listed business (their own email included) and can ask for a set-password link for any of its owners; whoever holds that link chooses the owner's password. An owner holds every role in the business. So the role, and a stolen session of it, reaches every business's data. A System Manager on the platform site can give themselves the role, so they count the same. This is what running the platform means, and it is not hidden. What guards it: the role exists only on the platform site; the console states what each of these does and asks before doing it; a link for an owner who already has a password is refused by the server unless it is asked for a second time in so many words; and every request, owner added, link, suspend, bring back, retry and withdrawal is written to a history (`Tenant Event`: who, when, which business, which email; never the link) that the console shows and that cannot be changed or removed. Recommended before real customers: two-factor sign-in on the platform site, as few platform admins as possible, no other users on that site, and telling a business's owners when a link is made for one of them (needs email). | A platform that opens businesses must be able to let their owners in; pretending otherwise would hide the risk. Writing it down, asking, and logging make misuse visible. | `saas_platform/api.py` (`add_owner`, `new_link`, `history`), `Tenant Event`; System Settings → two-factor on the platform site. |
| D12 | When may the server's job drop a database? | Only one it can prove is a half-made site's own and empty. Before a site is made, the address must be free three ways: no folder, no database of the name Frappe would give a site at that path, and no other site whose settings name that database (a site that was moved keeps its old database). Clearing a half-made site asks the database's root, never the site's own sign-in, what is in the database; a company, or anyone beyond Administrator and Guest, means it is not touched; "could not tell" (wrong password, database down, settings that will not read) means nothing is dropped and nothing is moved. A database whose name is not the one made from the site's own path is never dropped. A web server entry is added only for an address the web server does not already serve for something else, and is tagged `# primeos <site>`. | A root `DROP DATABASE` reached by a wrong guess cannot be undone. Every doubt is resolved by refusing. | `saas_platform/run_job.py` (`check_free`, `drop_empty_site`, `database_state`), `tenant_provision.py`. |
| D13 | The Platform console is switched on (2026-12-22). | By the owner's instruction, at `platform.baza-boutique.com`, with `basith@realtyos.com` as its platform admin (the password is the one the owner gave; it should be changed, because this one account reaches every business: D11. Two-factor sign-in must not be turned on yet: the app's sign-in page has no step for the code, so nobody could sign in through it). The three sites that already ran were noted down in it as they are: Prime Group, Baza Realty Group and Prime Holdings (the spare site: listed, nothing in it changed, still not to be removed unless the owner asks). `basith@realtyos.com` is also still an owner inside Prime's and Baza Realty Group's own sites: the owner has said the SaaS owner should not be a business's owner, but taking the account out waits for their word, and for Baza Realty Group for a real owner to replace it. There is no subscription record yet (plan, period, renewal): a business is live or suspended. | A platform admin opens and suspends businesses from one place; each business keeps its own site and database. | `docs/DEPLOYMENT.md` (Platform console), `/opt/primeos/platform.json` on the server |
| D14 | A request that changes something must carry the session's token (CSRF). | The app's page (`www/prime_os.py`) now makes the token and hands it to the app, and signing in loads the page again so the new session has one. Before, a session started from the app's own sign-in never had a token and Frappe then skips its check: the only protection was the browser's own rule for the session cookie (SameSite=Lax). Found while trying the console on the live server. A tab left open while the same person signed out and in again elsewhere holds the old token: the app catches that one refusal, reads the new token from a fresh copy of the page and sends the request again (`frontend/src/csrf.ts`); where someone else is signed in by then, it loads the page again. After signing in, a person is only ever sent to a page of the app. | Defence in depth, most of all for the platform admin. | `primeos/www/prime_os.py`, `frontend/src/csrf.ts`, `frontend/src/pages/Login.vue` |
| D15 | A business's subscription is a note with a last day; it stops the business only where that is ticked. | The console keeps a plan name, a first day, the last day that is paid for (that day still works), a note, and "suspend it when the subscription ends", which starts off. No price is kept and nothing is charged. Where it is ticked, the server's one-minute run writes down that a suspension is wanted the day after (`jobs.end_subscriptions`) and carries it out as if the button had been pressed; writing down a later date brings the business back. A business a person suspended is not brought back by a renewal. A last day already past cannot be ticked for a running business: that is what Suspend is for. Days are counted by the platform site's clock. | The owner asked for subscriptions. A date typed wrongly must not be able to close a paying business, so the default does nothing. | `saas_platform/api.py` (`set_subscription`), `saas_platform/jobs.py` |
| D16 | For now only Prime Group's site is worked on for real use. | The owner (2026-12-22): the first tenant is the one that will be fully operating; when a new client comes, their server and set-up are talked through then. So no subscription is filled in for anyone, Baza Realty Group's site and the spare Prime Holdings site stay as they are, and the building goes into Prime's ERP. `basith@realtyos.com` was taken out of Prime's site as an owner the same day (it had made no records there and had never signed in); it remains Baza Realty Group's only owner until that business has one of its own. | The owner's instruction. | - |
| D17 | Enquiries from the public website are kept in the Platform console. | The website's form posts to `saas_platform/enquiries.py` (`enquire`), the only platform call anyone may make without signing in. It only adds a line, says the same whatever is stored, takes 40 an hour for the whole site and 3 a day from one email, and drops what fills in a field no person sees. The platform admin works down the list (New, In talks, Won, Closed), opens a business from one, or deletes it for good. Nothing is emailed: no outgoing email is set up. | Nobody signs up by themselves yet: a person talks to each client first (the owner, 2026-12-22). | `saas_platform/enquiries.py`, `frontend/src/components/PlatformEnquiries.vue` |
| D18 | The product is sold as RealtyOS; Prime's own system stays PRIME OS. | A business opened from the console gets the name RealtyOS in its menu and on its sign-in page (`branding.PRODUCT_SOLD`, a site-wide default). Sites already running keep PRIME OS until someone changes `primeos_product_name` there. | A client should not find another company's name on the system it bought. The owner's own account and the website's address use the name. | `prime_os/branding.py`, `tenant_setup.py` |
| D19 | Sample data on a business's site (`primeos/demo`). | Loaded and removed only from the server, never from the app, and only when the site's own name is given as confirmation; never on the platform's site. Every record it makes is listed in `Demo Record`. While it is there the top bar says "Sample data". Removing it takes away those records and nothing else: if a person has changed one, or tied a record of their own to one, it stops and says which (`discard_edits` drops changed sample records; a real record is never let go). Nobody is alerted about sample payments or stages. | The owner asked to see every department with realistic Sri Lankan data. Invented figures must never pass for the business's own, and must come off without a trace. | `demo/loader.py` (what is made), `demo/removal.py`, `demo/data.py` (names and amounts, all made up). |
| D20 | The system checks (`primeos/system_check`): who sees them, when they run, what they leave behind. | Results are kept only on the platform site (`Tenant Check Run`) and shown only to a Platform Admin. The business's site gets no record, log, menu item or notice. Each live business is checked once a night, between 1 and 5 on the platform's clock, one at a time, for at most 5 minutes; "Check now" in the console asks for one at once. A check reads the data and walks through each flow in a transaction that is always rolled back, sending nothing. Its report holds record names, never people's details. The last 60 runs of a business are kept. | The owner asked that only the platform's owner sees them. Nights, because a run holds a few records locked for a moment. | `saas_platform/jobs.py` (`next_check`, hours and number kept), `infra/server/tenant_provision.py` (`CHECK_SECONDS`). |
| D21 | What a subscription opens (`primeos/plans.py`, `plans.json`). | Four plans, House, Street, Tower and Skyline, each with everything the smaller one has and more; the AI Studio is in Skyline only. One file lists the features: the website draws its comparison from it and the software closes screens, the calls behind them and the records by it. The plan is chosen in the console and written by the server in the business's own `site_config.json`, where nobody at the business can change it. A site with no plan has everything, so Prime, Baza Realty Group and the spare site are as they were. A smaller plan hides, and never deletes. The number of people included is not enforced: the console shows how many a business has, and the owner charges for more. | The owner: different subscriptions have different features, and the Studio is for the highest. | Console, Subscription, Plan; `plans.json`. |
| D22 | In which currency a business keeps its books. | Chosen when it is opened: the country's own currency, or US dollars. The financial year, the time zone and the number format follow the country (`countries.py`). It cannot be changed once the accounts are in use (ERPNext's rule). | The product is sold outside Sri Lanka. | `tenant_setup.py`, New business in the console. |
| D23 | When is an instalment overdue? | From the day after its due date while any of it is unpaid, part-paid ones included, everywhere (Collections, reports, alerts). | Part-paid instalments were left out of the alerts, so money still owed was not chased. | `payment_plan_utils.is_overdue`. |
| D24 | Which customers a person limited to some companies sees. | On the CRM screen: those with dealings in their companies, those with none yet, and those they entered. ERPNext's Customer itself has no company, so a customer's name can still be found when choosing one in a form. | A customer may buy from two companies of a group; the list must not show the other company's buyers. | `crm_report.py`. |
| D25 | Commission paid, discount limits, files. | A commission is marked paid by Finance Manager, Group CFO or System Manager, with the date; an agreement whose commission is paid cannot be cancelled until that is taken back. Cancelling a sale that has payments is allowed, and says that they stay in the accounts until refunded. Each role's largest discount is set on the Sales Pipeline screen. Files on a record are private; only the person who added one, or a System Manager, can remove it. | Safe defaults for steps that were missing from the screens. | `commission_entry.py`, `discount_approval.py`, `documents_report.py`. |
| D26 | Prices on the website. | The owner sets the prices in `website/content/plans.json` (US dollars, rupees and Indian rupees); other currencies are worked out from the dollar and rounded. A visitor sees the currency of the country their address is in, with no switch to change it; US dollars where the country is not known within a second. The address is looked up on our own server in a file of address ranges, is not stored, and is sent to nobody. | The owner: one currency for each country, dollars as the main one, no switching. | `website/content/`, `infra/server/place/`. |
| D27 | The surroundings behind the Studio's building. | One picture turned with the building, with Galle Face and the skyline on one side and Port City on the other, marked "AI concept visual". Which side of the building is which is set on the project, and the wording on the plan ("City view", "Marina view") comes from there. | The owner's request; no real panorama from the site yet. | The project's media, kind Panorama. |
| D30 | When does a Sri Lankan business's financial year start? | In April, as the tax year does, for businesses opened from now on. Sites already set up keep the year they have. | The other choice, January, is changed on the site before anything is posted. |
| D31 | Sample staff and HRMS's birthday and anniversary emails. | While sample data is on a site both reminders are off, and removing the sample puts them back. Sample staff have no email address. | Nobody is congratulated who does not exist. |
| D32 | A sample record whose number was given to a real one. | Sample records are known by the moment they were made, not only by number, so the real one is never removed. A renamed one is followed; files a person added to one stop the removal. | |
| D33 | Holding and quoting a home from the Studio (`studio.sell_home`). | One request makes the customer (if new, in the "Individual" group), the quotation at the list price and the reservation, each with its own permissions and rules; if one is refused, none is kept. Holds last 1 to 60 days. Discounts stay on the Sales Pipeline screen, where they are approved. | A buyer's name typed for the welcome is not saved unless a home is held or quoted for them. |
| D34 | A private page of one home, sent to a buyer on WhatsApp (`property/buyer_link.py`, Buyer Link). | The only screen without a sign-in. The link carries the record's name and a signature made from the site's secret key; the signature is not stored. It opens one home, no other home or buyer, and shows a price only if the salesperson chose to. Links last up to 90 days and can be switched off. | It is sent from the salesperson's own WhatsApp (a wa.me link), so there is no WhatsApp Business account and no cost. Opens are counted by the page, once per 30 minutes, not for signed-in colleagues; the page tells the buyer so. Changing a site's `encryption_key` ends every link sent. |
| D35 | The owner keeps one list of clients over all systems, in Baza ERP. How does PRIME OS obey it (`saas_platform/client_list.py`)? | The platform's site asks the list about each business, by web address, every five minutes, and uses the suspension that is already there. A business's own site asks nothing and holds no key. What the list switched off, the list brings back; what a person suspended stays a person's decision, and a business whose paid time ran out meanwhile stays shut for that. The console says why it is shut and does not offer Bring back. | A list that does not answer, or refuses the key, changes nothing. The platform's own site is never asked about. |

## Accounts department (D28, 22 December 2026)

**What.** A department of its own, "Accounts", at `/prime-os/accounts`, arranged like the accounts home of the
Baza Group ERP: an overview with cards, then sections in six tabs. Money: payments, petty cash, bank
reconciliation. Ledger: journal entries, general ledger, chart of accounts. Statements: trial balance, profit and
loss, balance sheet, cash flow. Customers and suppliers: ageing of each, statement of account. Set-up: fixed
assets, tax rates, health check.

**One ledger.** Nothing is stored apart from ERPNext. Every figure comes from ERPNext's own reports or from GL
Entry; every write is an ERPNext document (Payment Entry, Journal Entry, Bank Transaction, Asset, Account, tax
template) saved with the person's own permissions. Period closing, frozen dates and roles stay ERPNext's. A payment
taken in Collections is the same Payment Entry, so it shows once, marked "From Collections"; cancelling it here
gives the instalment back.

**Who sees it.** Two conditions, both checked on the server in every method (`accounts_desk/access.py`):
1. the site setting `primeos_accounts` is 1 (default off). For now only Prime's site has it;
2. the person holds ERPNext's Accounts User ("Works on accounts") or Accounts Manager ("Runs accounts"), given in
   the Admin Panel. ERPNext's Auditor role does not open the department.
Companies follow the person's company access, as everywhere else.

**What the switch does not do.** It governs this department's screens and methods. ERPNext's own document API and
desk still follow ERPNext roles, so someone with an Accounts role on a site without the department keeps what
ERPNext gives that role.

**Safe defaults taken, open to change by the owner.**
- Reports are for one company at a time. The overview, payments and journal lists can take all companies together,
  only when they keep the same currency; different currencies are never added up.
- A payment between two currencies is recorded here: the amount on each side, or the day's rate from Currency Exchange.
  A difference in rate goes to the company's exchange gain or loss account. Petty cash is counted in the box's own currency.
- A cash count is written as a comment on the cash account. A difference is posted only if the person ticks it and
  chooses the account.
- An asset added here is one already owned: its cost is not posted again. New purchases come in by purchase invoice.
- Putting an asset on the register, and tax rates, need "Runs accounts" (ERPNext's own permissions). Purchase tax
  templates also need ERPNext's Purchase Master Manager.
- A bank is first added by a System Manager (ERPNext's permission); after that accounts staff can use it.

**Not taken over from the reference.** Payroll (HR has it), budgets, import of past totals, an accounting lock
setting (ERPNext's period closing does it; opening balances go in as an Opening Entry), receipt photo upload, brand
filter, "where to cut cost" hints.
- "Today" on these screens is the business's day as the server says it, not the browser's.

## Support desk (D29, 22 December 2026)

**Support desk: email becomes a ticket on the platform console; an agent works on it; the owner sends.**

- *Own small reader (imaplib/smtplib), not Frappe's Email Account.* Email Account files every email as a
  Communication, saves attachments as Files, marks mail read, notifies the people in a thread, and would become an
  outgoing account for the whole site. Ours only looks (BODY.PEEK on a read-only folder), stores text, and lists
  attachments by name and size. Mail is never marked, moved or deleted.
- *What clients write is data, never instructions.* It is stored and shown as text, and the agent gets it only
  under `untrusted_from_client`, with `read_this_first`.
- *An email joins a ticket only when the sender is the ticket's own* and the mail server did not say the sender
  failed its checks. Anybody else naming a ticket gets one of their own, with a note.
- *A reply is a draft until the owner sends it.* "Send simple answers without asking me" is off by default. When on,
  a reply goes by itself only if every rule in `support._may_answer_alone` agrees: ticket sorted as How-to, no word
  about money, prices, access, passwords, or changing or deleting data in what was asked or answered, a sender we
  know as the owner of one business, no link or address, no other business named, one per ticket, 20 a day. The
  agent cannot move a ticket out of the owner's subjects. The word list over-catches on purpose: such a ticket only
  waits for the owner.
- *No mail loops.* Automatic mail is never answered; one acknowledgement per ticket, 3 a day per sender and 60 in
  all; it repeats nothing the sender wrote, so it cannot be used to send a message to somebody else. After 30 emails
  a day from one sender the rest stay in the mailbox.
- *Better unsent than sent twice.* A message is marked before it leaves; one left at "Sending" says so on the console.
- *Changing the address or a mail server asks for the password again*, so a saved one cannot be sent elsewhere.
- *The agent's functions run on the server only*: `echo '{"do":"list"}' | bench --site <platform> execute
  primeos.saas_platform.support.agent` (list, note, sort, reply). They are not callable from a browser. Faults come
  back as `{"error": …}` because `bench execute` runs a function a second time when it raises.

## Sunlight in a home (D35, 23 December 2026)

- *The direction of a view is recorded, never guessed.* Nothing in the system says which way a building stands, so the
  tab shows nothing until whoever may edit the project sets a compass direction for each view (kept with latitude and
  longitude in the hidden Project field `prime_sunlight`). The place is prefilled with the main city of the time zone
  and named, so a wrong one is seen.
- *Real sun, sample rooms.* The sun's place comes from the date, clock, latitude and longitude. The rooms are the
  sample layout, with glass to 2.3 m, a 2.7 m ceiling and a balcony above. Clouds, neighbours and the building's own
  other wings are not counted, and the screen says so.
- *The Studio and the buyer's page give the same times.* Both measure one drawing whose proportions depend only on the
  home's bedrooms and area (`homeAlone`), not on the homes beside it.
- The 3D tower keeps its own sun over Colombo and does not turn with the recorded directions yet.

## Buyer link, after review (D36, 23 December 2026)

- The payment plan on a buyer's page is the one the salesperson picks. With none picked the page shows the price alone,
  so a plan saved from one customer's deal is never shown to another by accident.
- Numbers are cleaned in the record itself, so the Desk and the API follow the same rules as the Studio.
- Deleting a home deletes its links; removing the sample data does too.

## Homes side by side (D37, 23 December 2026)

- Up to three homes of one project, chosen from "Find my home" or on a home itself. The choice lives on the screen only:
  nothing is saved about a buyer.
- It marks the lowest price and the largest size as facts and recommends nothing. With prices hidden, no figure shows.

## The buyer's brochure, and what the review changed (D38, 23 December 2026)

- The brochure is printed by the browser from the private link itself (`/prime-os/home/<token>/brochure`), so it can never
  say more than the link: no price unless it was chosen, one home, one name. No PDF is kept on the server.
- A buyer link can always be switched off: its number and payment plan are checked only when they change, and a payment
  plan may be renamed or deleted after a link has shown it.
- A project keeps its own time zone for sunlight. A place that cannot keep that clock is refused.
- `npm test` in the frontend checks the sun's times against known sunrises and sunsets.

## Sharing homes, a QR code for each, and asking for a visit (D39, 23 December 2026)

- A buyer who likes several homes gets one private link with all of them (up to six of one project), not one link each. The
  brochure, the building and its amenities are on the same page.
- WhatsApp and email open in the salesperson's own apps with the message written. The server sends nothing, so no mail
  account is needed and the buyer can answer the person they met.
- Every home has a QR code of its own, for a door, a model or the screen. Its page never has a name or a price, because
  anyone passing can scan it. It closes by itself when the home is sold and can be switched off on the home. Nothing is
  stored for it: the address is signed with the site's own key, so it cannot be guessed or turned to another home.
- "Book a visit" is the one thing a guest can write. It makes a Site Visit marked Requested, for the sales team to confirm,
  and finds the lead by phone number or makes one. A requested visit is not counted as a visit in any report. Asking again
  moves the request instead of adding one. The page never says whether the number was already known.
- `npm test` now also checks the types of our screens. The command used before (`vue-tsc -p .`) read no files, so it
  always passed.
- After review (same decision): a home's printed code holds the home's own key, not its name, so a renamed home keeps
  its code. A number typed at a printed code never moves a request a buyer made on their private page. A private link
  has one visit ahead of it; moving a confirmed one makes it wait to be confirmed again. A lead is also found by email,
  and an email already on another lead is left off the new one. At most 20 requests from one printed code wait at a
  time. A visit asked for on a sample home is sample data and goes with it. The days offered are the business's
  calendar days, not the visitor's. A wing with more than 300 homes is printed some levels at a time.

## D40 — The Management Panel: every department's dated work on one screen, and a word when it is missed

Asked for by the owner after seeing a "company run by 100 AI agents" screen: one panel so that nothing is missed, and a
notice to the person responsible when something is.

- `prime_os/watch.py` holds 14 checks in 8 departments. Each reads records the business already keeps and sorts them by
  one date into coming up, waiting and missed. They are plain rules run by the scheduler every hour. No AI model is
  asked anything, so the panel costs nothing to run, and the screen does not call the checks "AI agents".
- The number of days in each check is a starting point we chose, not a policy of the business. A System Manager changes
  it or switches a check off on the panel itself.
- When a record is missed, the person responsible is told once in the bell (the salesperson of a visit, the owner of a
  lead, the person who made a quotation or order; where nobody is named, those who hold the department's role and can
  see that company). If it is still missed two days later (changeable), their manager is told once, or the Super Admin
  where there is no manager above. `Watch Alert` remembers who was told; the memory goes when the record is no longer
  missed.
- Nobody is told about sample records. The panel shows them with a "Sample" tag.
- Overdue instalments and construction stages keep the daily alert they had (`automation.py`); the panel shows them and
  leaves the telling there, so nobody is told twice.
- A person sees only what they may read anyway: each check goes through the doctype's permissions and the person's
  companies. A check whose records the plan does not include is not shown.
- After review (same decision): nobody is told about a record they may not open, whoever is named on it; more than three
  new misses in one check come as one notice; switching the telling off and on tells nobody twice; a check that fails is
  written to the error log and the others go on. A visit moved to another day waits from the day it was moved, a quotation
  that led to a reservation counts as answered, and a contract that has ended stays on the panel for 30 days (ERPNext marks
  it Inactive the same night). A check that is switched off is listed on the panel, to be switched on again.
- Accounts has seven checks: supplier bills to pay, customers' invoices not paid, bank statement lines nothing in the books
  explains (missed after 7 days), and payments, journal entries, supplier bills and customer invoices left as drafts (missed
  after 3 days). Buyers' instalments stay with Collections, so a sum is never asked for twice.
- Notices go to the bell inside PRIME OS only. Sending them by WhatsApp or email, or an AI-written morning summary,
  would cost money and has not been built; it waits for the owner's approval.

## D41 — Prime Marina's real data, from the developer's brochure

The client sent the 71-page brochure and asked for the sample project to be replaced with the real one. Everything it
says is in `projects/prime-marina/project.json`; the pictures travel beside that file and are not in git. It is loaded
by `property/project_book.py`, which works for any other project given in the same form.

**What the brochure says, and is used as it stands:** 30 types of home with their plans, sizes, bedrooms, bathrooms and
features; the place of every home on its floor; the amenities with their numbered map; the specification; the design
team; the figures of Port City Colombo; its pictures (and a short silent film we made by moving over ten of them); the address, phone and website.

**What we had to read out of it, to be confirmed by the client:**
- 653 homes in Tower A and Tower B. "Up to 17th floor" is read as floors 2 to 17 (two storeys of shops and entrance
  stand below), "18th and above" as 18 and 19 on the side wings, where the penthouses begin on 20, and 18 to 23 in the
  middle. Homes of type 4A, 4B and 3B stop at 19. TA23 (type 3B) begins on the ground, as drawn. TA9 is on 3 to 23.
  TA12A13 is taken as 18 to 22, though a penthouse is drawn close to it on 22.
- Penthouses 3 and 9 rise through three floors (20 to 22); the others are on one.
- Numbers such as PM-TA17-12 are the place on the plan and the floor. The brochure gives no numbers of its own.
- The names of the views ("Pools and waterfront", "Courtyard and pools", "Courtyard and waterfront", "Marina side",
  "Marina and waterfront", "Waterfront") are ours. The brochure prints no view for any home. The directions come from the north arrow on the floor plans.
- The outline of each home was measured from the floor plan pages and fitted to the sizes of the home plans. Neighbouring
  homes are often the mirror of the one drawn; the screens say so.
- Pictures are named by what they show where the brochure has no caption.

**What is left out or empty:**
- Prices, and which homes are sold or reserved: the brochure has none. Every home came in as Available with no price.
- The dates of building and handover. The nine sample stages went with the sample.
- Two figures that look like misprints ("40 ha including green space and beach", "101 ha swimmable lagoon").

**How it is built:**
- The outline ("plate") is kept on the Project. With one, the 3D building, the level plans, the sun and the buyer's page
  are drawn from it; a project without one looks as it did before.
- Where the real plan of a home is shown, nothing is made up beside it: no sample room layout, and the sunlight speaks of
  the balcony side only.
- What buyers read about a project (Project Profile) can be edited in the Studio by whoever may edit it.
- Loading takes the sample homes away first and refuses if real sales work has touched one, if a home somebody edited is
  still of a sample type, or if somebody added a picture to a sample type. The sample's picture files are deleted only
  after everything else is safely in. A second run adds only homes that are not there; it never undoes a price, a new name
  or a picture taken down.
- The 360° surroundings stay, labelled "AI concept visual", until there are drone photographs.
- The brochure names the developer "Prime Melwa Portcity (Pvt) Ltd"; the company in the books is "Prime Melwa (Pvt) Ltd".
  The first is shown to buyers, the second keeps the accounts.

## D42 — Prime Marina: furnished homes, views, films and demo prices

Asked for: demo prices until the real list comes, the marina and skyline as each home sees them, and the look and
smoothness of the earlier sample for every home and its walkthrough.

**Demo prices:**
- Worked out from public asking prices for the project and for Port City (`projects/prime-marina/project.json`,
  `demo_prices`, which names its sources). They are indicative; no price list of the developer was seen.
- Every place that shows one says "Demo price". A quotation and a hold may be made on one, for practice. A sale
  agreement may not: it asks for the real price first.
- Setting a real price takes the mark away and needs no discount approval, also while a home is held. A discount on a
  demo quotation is not carried to the real price.
- Properties has a price list to download, fill in and upload. One bad line and nothing is changed.
- The price list does not guess: a price in another currency, or with a comma that does not part thousands ("59,5"), is a
  bad line.
- A home that never had a price can get its first one while it is held, since no agreement can be drawn up without one.

**Pictures of the homes, and what is round them:**
- Each of the 34 plans (three storeys for penthouses 3 and 9) was built in 3D on our own computers from the brochure's
  floor plan and furnished in the manner of its pictures, by day and by night. No AI and no credits. The screens say that
  the furniture is a suggestion.
- The marina, bridge, canal, towers and coast were drawn from the brochure's aerial pictures. They are an illustration,
  not a survey, and are called that.
- A home shows the look-round view of the nearest viewpoint drawn on its own side of the building and near its own
  floor. A side that has none yet shows the pictures of the view only. (An earlier note here said 59 viewpoints; that
  was wrong.)
- A home stands on its own dark blue ground, as in the earlier version. It was tried in front of the sea and sky and
  looked cut out. The surroundings are kept for the building, the opened floor and the view.

**The walkthrough:**
- Order: arriving, up to the level, down to the home, through the living room to the balcony, the other rooms, and last
  the view this very home has, by day and as evening comes.
- The way down to each home is a film of its own plan, made on our own computers.
- Six films were made with Higgsfield from the brochure's pictures: the arrival and one for each interior style (1, 2, 3
  and 4 bedrooms, penthouse). 96 credits, approved beforehand, none made twice. They are labelled "AI concept visual".
  The sea they end on is not the view of a particular home; the view that follows is.
- One player for each film, fetched before its turn. Two players of one film make the second wait for the first.
- The pictures and films are not in git. They travel as a folder and are loaded with `project_look.load`. A picture, film
  or room mark somebody put there themselves is left alone.

## D43 — The view from a home leads with photographic pictures, the brochure's first

The user compared the drawn views (D42) with the earlier version and wanted the earlier look, using the brochure first
and the earlier pictures where it has none.

- Each picture says which sides of the building and which floors it fits (`sights` in `look.json`). A home shows those
  for its own side and height, best first: level 2 sees the marina from among the palms, level 15 the skyline, a
  penthouse the terraces.
- Brochure pictures are shown as they are; the earlier ones are labelled "AI concept visual". On the marina side the
  town is on the left and the sea on the right, as it really is there; four earlier pictures that had it the other way
  round are mirrored.
- A line under them says they are illustrations of the view from that side at about that height, not taken from that home.
- The drawn view, which does stand in the right place, stays as "Look round".
- The walkthrough ends on the first two of these pictures.
- A project may have 1,000 files (it was 200): the pictures of Prime Marina alone pass 200.

## D44 — Demo sales on a real project, marked and cleared in one step

Asked for: "mocked reserved sold details too … I'll update real inventory and pricing to change".

- `property/demo_sales.py` shows some homes as Sold or Reserved: more on the lower floors, the same homes every time. It
  sets the status only. No customer, reservation, agreement or payment is invented, so the money screens stay true.
- Such a home is marked `status_is_demo`. The Studio, the Properties list, the price list and the dashboard say "Demo".
- A buyer's own page and QR code never show it: there the home is available, as it really is.
- A home's real price can be set while it is shown as sold for a demo. A home with a real visit, quotation, reservation
  or agreement is never used.
- Such a home can still be shared, held and quoted for a real buyer; a real reservation takes the demo mark away.
- "Clear the demo sales" (Properties → Price list) makes them all available again. Real sales are not touched.

## D45 — The meeting guide and the client sheet

From the user's sales playbook (study: `docs/playbook/PHASE0_SALES_PLAYBOOK.md`; parts 1 to 3 built).

- The Studio has a "Meeting guide": a side panel for the salesperson with the playbook's eight steps. It hides while
  presenting, and nothing of it is on a buyer's page.
- The answers are one record, "Client Meeting", saved as they are given. A meeting that was interrupted can be opened
  again. The CRM shows the latest one on the lead as the "Client sheet".
- A new buyer becomes a lead of the project's company with the salesperson as its owner. A phone number the company
  already knows is that lead, so nobody is entered twice.
- "Homes that fit" and Hot/Warm/Cold are plain rules (`studio/meeting.ts`), not AI, and the screen says why. The
  salesperson can change the temperature. The price ranges come from the project's own price list.
- Nationality is kept for the paperwork. It never changes the homes, the price or the temperature.
- While demo sales are shown, the guide tells the salesperson not to say how many homes are left. It gives no rental
  or yield figures.
- The guide comes with the AI Studio plan. The record is open to the sales roles, for their own companies. It is
  deleted with its lead, and it is the salesperson's own note: only the sheet's fields are taken from the screen.
- The homes a buyer likes belong to their meeting: closing it empties the list on the screen, so the next buyer starts
  with none. Closing with unsaved answers says so first.
- A lead marked "Do Not Contact" who comes in is still that lead, and the guide says how they are marked.
- Present also works where the browser gives a page no full screen (an iPhone): the Studio fills the window.
- Parts 4 to 6 of the study are in D46.

## D46 — Answers to objections, follow-ups and the manager's view

- **Answers.** `sales_pipeline/objections.json` holds 26 objections: the playbook's eight and 18 more. Each has words to
  say at once, a question to ask back, and what has to be confirmed first. The words said at once hold no facts and no
  figures. A sales manager writes the facts for a project and confirms them ("Sales Answer"); until then the sales team
  sees "No confirmed answer yet" and promises it in writing. Changed facts are confirmed again, by whoever changed them.
- **Listening** is the browser's own speech recognition, and the words are matched with phrases on the screen
  (`studio/objections.ts`). It costs nothing, it is not AI, and the screen does not call it so. What is said is not
  recorded, kept or sent to our server. Some browsers send the sound to their maker to turn it into words, so the
  salesperson is told that, and asks the buyer first. It stops when the guide is hidden, while presenting, or when the
  page is left. Where the browser can do it on the device, that is used. English only for now; typing always works.
- **An AI that writes its own answers** to what is said is not built: it costs money for each meeting, and needs the
  owner's approval of the price.
- **Follow-ups** ("Meeting Follow-up") are made once, when a meeting is finished: thank-you the same day, written answers
  within a day, a call on day 3, a weekly update, and the next step agreed. Meeting again takes the place of what was
  planned before, but written answers stay owed. Marking a lead "Do Not Contact" or lost closes them. The sales roles
  cannot write the record itself: only the owner of a follow-up or a sales manager closes it, through the app.
- An old meeting finished late does not touch the plan made at a newer one. A meeting that will not go on is "put away"
  (`left_off`) by its salesperson or a sales manager: no follow-ups, and no more reminders.
- On Android the browser makes a sound at every start of listening, so there it is one tap for each time the buyer speaks.
  Listening was tested with a stand-in for the browser's recogniser, not yet on a real phone.
- Messages open in the salesperson's own WhatsApp or mail, already written; nothing is sent by the server.
- The Management Panel has two new checks (follow-ups, meetings not finished), and no longer calls a lead "not followed
  up" once somebody has met them.
- **Overview** is for sales managers (System Manager, Sales Manager). It counts what was written down in meetings.

## D47 — My Workspace: who to contact today, and the morning summary

- **Rules, not AI.** The owner chose the free versions. `sales_pipeline/assistant.py` reads records that exist already
  (visits, follow-ups, new enquiries, holds and quotations near their last day, private pages opened, buyers gone quiet)
  and puts one card per buyer in order, with every reason in words. The screen says the order comes from fixed rules.
- **Nothing is sent.** The first words of a message are filled in (`salesMessages.ts`) from the record only; the
  salesperson reads, changes and sends them from their own WhatsApp or mail.
- **Writing it down** makes a "Buyer Contact". The buyer leaves the list until tomorrow, unless they ask for a visit or
  open their page after that. "No answer" closes nothing, so they come back. A buyer reached moves from Open to Replied.
- **Who sees what.** A salesperson sees their own buyers; a sales manager also those nobody looks after, and the whole
  team on request. Buyers marked Do Not Contact appear only for a visit or a follow-up that was agreed.
- **The morning summary** (`prime_os/morning.py`) is for those who lead. Each line is shown only to those who may read its
  records; amounts are never added across currencies. Sample records count on the screen, with a mark.
- **One notice each morning** at 06:30 in the site's own time, to those who sell or lead and have something to hear.
  Sample records stay out of it. Each person can switch it off, and "quiet" in Watch Settings stops it for all.
- **Not built, because they cost money:** an AI that writes or answers freely, and WhatsApp or email sent by the system.
  Each needs the owner's approval of the price first.
- **After the review.** A buyer nobody looks after (scanned a QR code, or their salesperson left) is shown to the sales
  manager. A customer of two companies has a separate story in each. A visit time that has passed is not proposed again.
  Only a call can go unanswered. "Nothing is overdue" is said only to those who may read the payment plans.

## D48 — One search box

- **One box in the top bar** (Ctrl K) finds buyers, customers, homes, projects, quotations, reservations, agreements,
  agents, suppliers, land, requests, contracts, people and the screens of the menu (`prime_os/search.py`,
  `SearchBox.vue`). A phone number is found however it is written.
- It finds only what the person may read, in their companies (and the one chosen in the top bar), and only what the
  subscription opens. A buyer or a home first shows a card with what is on record, with Call, WhatsApp and Email.
- **Find my home is a panel in the page** (24 December, asked for by the owner in place of the thin bar with drop-down
  lists that stayed on top): a budget slider and buttons for bedrooms and view, always open, on the Studio's first screen
  and inside each project above the building. A choice lights up the building at once and lists the homes that fit. The
  project's cover has a **Find my home** button that goes to it, and so has the head of an open home. The slider goes
  through the homes by price, so a few very dear homes do not take up most of it.
  It also stands first under Sales & Customers in the menu, first among the screens in the search box, and above the
  list in Properties (every project at once).

## D49 — Hidden projects

- **A project can be put out of sight** (Projects → Hide) and brought back (Hidden projects → Show again). Nothing is
  deleted. ERPNext's own field holds it: `Project.is_active = "No"` (`property/hidden.py`).
- Its homes, home types, building stages, site reports and bills of quantities go with it, from lists, pickers, counts,
  the dashboard, the Studio and the search.
- **Buyers and papers stay**: leads, quotations, sales, payments. Money that was agreed does not vanish because a
  project is out of sight.
- It is tidiness, not secrecy: a record opened by its name, or a buyer's private page, still opens.
- A buyer's payment plan still shows its building stages. A new request in Customer Service cannot pick a home of a hidden
  project: show the project again first. ERPNext's own Profitability Analysis and timesheet invoicing leave it out too.

## D50 — A new project from the Studio

- **"Add new project"** on the Studio's first screen, for whoever may see the Studio and create a project. A sales manager
  may not create one, but adds its home types, homes and prices. After the name and the company,
  the project opens with five steps: the words, the home types, the homes, pictures and plans, prices. Each step shows
  what is done, and opens later under "Project set-up".
- **Homes are added in one go** (`property/add_homes.py`): what stands on a floor, and from which floor to which. The
  number and the codes are shown first; then all are entered, or none. At most 1000 at a time.
- The percentage built says "(sample)" while any stage is sample data. Prime Marina's seven stages (18% in all) are sample,
  without dates, until the figures from site are entered.
- The building, its floors and a sample floor layout draw themselves from the homes. Real drawings, photos and films are
  uploaded in the same place. A photo-real model like Prime Marina's is separate work for each project.

## D51 — A home on several floors is one home

Penthouses 3 and 9 are each one home on three floors (levels 20 to 22). The screens showed one floor's picture beside
"4 bedrooms", which looked like a mistake. Now:

- **The whole home comes first**: one picture of its three floors standing above each other, joined by the lift and the
  stairs, with a mark on each floor. Above it stands a row that is always in sight: "Whole home · First floor · Second
  floor · Third floor", each with its level and its bedrooms. The same on the customer's page.
- **The bedrooms are counted from the plans**, floor by floor, and said in words ("4 bedrooms: Master bedroom 1 and
  Bedroom 2 on the first floor (level 20); …"). Maid's rooms are not counted as bedrooms, as in the brochure.
- **Such a home is on each of its levels.** Levels 21 and 22 count it, draw it and say "rises through this level from
  below"; on the level plan it carries "Floor 2 of 3".
- `project_look`: a home entry with `"whole": 1` is the picture of the whole home; a mark with `"floor": n` leads to
  that floor's picture. `load(..., marks=1)` puts the marks again on pictures already there (it then overwrites marks
  somebody moved, so it is only for a corrected set of pictures).
- Corrected against the brochure in the same round: the outlines of TA1, TA2, TB13 and TA17A18 (mirrored), TA15A16,
  PH6, PH8 and PH11 on the level plans; the corridor of level 23; the compass, which stood on a side name; the ground
  floor, which now shows the outline of the building round its single home. Facts: the structural engineer, the
  developer as printed, the land and lagoon sizes, the rooftop amenities, and that the brochure prints a specification
  for 1, 2 and 3 bedroom homes only.
- **Left open, for the developer**: PH6 is drawn on level 22 where the table also puts PM-TA12A13-22 (ask before either
  is sold); the brochure gives two different floor ranges for several types; PH3 is printed as 3,000 and as 2,999.26
  sq ft and names "Master Bedroom 3" twice; TA14 is 822 and 823 sq ft. We kept what the plan pages show and changed
  nothing else.

## D52 — The earlier pictures beside the brochure's

The furnished rooms and the evening pictures of the building made for the earlier version are attractive and fit the
real building. They are AI pictures, not the developer's.

- Each home type shows the brochure's own room pictures first, then six of the earlier ones for its size (the homes on
  three floors get the ones with the stairs and the double height). The gallery of the building gets nine: from the
  marina by day and at dusk, at night, the promenade, the pool, the arrival, the gym, the lounge, a rooftop at sunset.
- Every one of them carries "AI concept visual", on the staff screens and on the customer's page.
- The earlier aerial picture is left out: its site does not look like the real one.
- `project_look`: `rooms` on a type and `gallery` on the project. Ours are put in, changed and taken away by the look;
  a photograph somebody uploaded stays, and one of ours with the same name is left out.

## D53 — The real skyline in the views from the homes

The drawn views had city blocks of no particular shape where Colombo's skyline stands, and the sky picture behind them
had other towers painted on it. A buyer from Colombo sees at once that this is not the city.

- The known buildings are now built one by one and stand at their places on the map: Shangri-La, the One Galle Face
  tower and its two residence towers, the two ITC Ratnadipa towers with their bridge, the Lotus Tower, Altair, the
  World Trade Center, the Bank of Ceylon, Cinnamon Life, Galle Face Hotel and the Green, with the water between Port
  City and Galle Face. Map positions come from Wikimedia Commons; the order from the marina was compared with
  photographs taken there at night. The buildings round them were only filling at first; D55 put the real ones in.
- **How far to trust it**: the bearings follow the map, and the place of the building in Port City is worked out from
  the brochure, not surveyed. Shapes and heights are simplified. It stays "Illustration". Only photographs from a
  drone at the height of each floor would settle it.
- Which homes have it: **only the marina side (155)** looks over the skyline. On the side towards the bridge (175) the
  building's own wing covers it, and the sides over the pools, the canal and the sea (245, 255) and the garden (335) do
  not have it. Only side 155 carries the names of the buildings.
- **The pictures that look like photographs open first** (24 December: the owner does not want buyers to meet a picture
  that looks like a computer model). The brochure's picture that fits the side and the height of the home leads
  everywhere, also in the walkthrough; the drawn view stands behind "Look round", because only it is made for that very
  side and floor. The pools and the bridge from a balcony are shown to the homes over the pools (255) too, with the
  words "from the next wing", since those homes see the same place from another side.
- **The home's own view now looks like a photograph too, and leads** (the owner approved the credits, 24 December). All 15 day
  views and 10 evening views were finished by an AI over our own computer pictures: every building, floor, boat and tree
  keeps its place, only the materials and the light change. Each was laid over the picture it was made from and compared.
  A view with `concept` in look.json opens first and carries "AI concept visual"; the brochure's pictures follow it.
  A plain computer view still stands behind the brochure's pictures.
- Five day views have no evening picture of their own and borrow the one from another floor of the same side
  (`night_floor`; the line under the picture says so).
- Known differences from our own pictures: on the marina side the two ITC towers are a little squarer by day from levels 7, 11 and 16,
  and from level 13 on the side of the bridge (175) the recess between two wings came out as a plain wall by day.
- The drawn view opens facing the skyline and carries the names of the buildings (the "Names" button hides them). The
  names lie on the water under the skyline, with a line up to each building, and the controls stay at the foot, so that
  no tower is covered. A building that another one hides from the home gets no name.
- **All twelve AI pictures of the view on the marina side are taken out**: the eight from level 9 up show an invented city,
  the four from the lower floors an invented marina with no city behind it. The brochure's picture from a balcony, which
  has the real skyline, stands for levels G to 19. They can come back as AI pictures made over our drawn views, with the
  real skyline, once the owner approves the credits.
- After dark each known building has its own light, taken from photographs from the marina: Shangri-La warm with its
  gold sign, the office tower dark with cool bands and a red line, the residences with few warm windows, the ITC towers
  with their slanted lines of light and the blue bridge, the Lotus Tower blue over a cyan shaft.
- `project_look`: a view may have `opens` (a compass direction) and `marks` (label, bearing, top).
- **Checked against published figures and recent photographs** (the owner asked for the look of the real skyline; their
  own two night photographs were the first reference). Heights follow the CTBUH Skyscraper Center: Shangri-La hotel
  134 m, the One Galle Face office tower 165 m, the two residence towers 194 m each; the ITC towers 224 m and 140 m with
  the bridge at about 100 m (Wikipedia, Ada Derana). Colours and shapes by day follow a photograph taken from Port City
  ("Colombo skyline 2024", Wikimedia Commons): blue glass in light frames, a light-coloured Lotus Tower shaft with a
  magenta bud, the ITC towers with their floors as light bands (their lines of light show only after dark), the low
  red-roofed hotels by the Green, and the Grand Hyatt further south (229.5 m, CTBUH). The day sky is bluer for the same
  reason. The photographs were used to look at only and none is shown in the product. They are marked free to use
  (CC0), but were uploaded by someone other than the photographer, so ask the photographer before showing one.
- **The light of the views** (the owner asked for a "wow" look): by day a late, warm sun from the sea side, a deep blue
  sky and clear air that grows paler with distance; after dark the blue hour with a warm band where the sun went down,
  windows of different brightness, lit yachts and restaurant, and a glow round the lights. This is the finish of the
  picture only. What stands where, and how high, is not touched by it.

## D54 — Goods in and out of the stores

An order could be placed on the screens, but its delivery and the use of the material had to be entered in ERPNext's own
desk. Now "Record delivery" (Inventory and Procurement) and "Use material" (Inventory) do it (`prime_os/stores.py`).

- The records are ERPNext's own Purchase Receipt and Stock Entry, made and submitted as the signed-in user, so stock,
  its value and the books follow by themselves. Nothing of our own is stored beside them.
- **Never more than is still to come, never more than is in store.** The order (or the store's balance) is held while it
  is checked, so two people recording the same delivery cannot count it twice. ERPNext's own allowance for receiving
  more than was ordered is not offered: change the order instead. Dates in the future, or before the order, are refused.
- **Who**: Inventory Controller and Procurement Officer record deliveries; only the Inventory Controller records use.
  Project Managers may read both. None of them can cancel one: a Stock Manager does that in ERPNext, where the books are
  put right with it.
- The storekeeper can now read purchase orders, prices included, because a delivery is checked against its order.

## D55 — Each home's own side behind the glass of its room pictures

The room pictures are of a show home, so a home that looks at the open sea was shown with the skyline in its living-room
window. Now the same rooms exist with each side of the building behind the glass, and a home shows the ones of its side
and nearest its floor, in the Studio, in the walkthrough and on the buyer's page.

- `look.json` has `rooms`: for a photograph's file, by view ("TA20-11"), the file for the homes that look that way.
  `project_look` keeps their addresses in the plate (`look.rooms`); the type's own rows stay as they are, so a room mark,
  a title or a photograph somebody uploaded is not touched. `studio.looks_of` puts the views of a home's side nearest
  first, `studio.room_as_seen` and `plate.ts asSeen` take the first one the room has, else the photograph as it is.
- Made without paid AI: the glass is cut out of the picture and the balcony view of that side (D53) is put behind it, with the
  camera level and the horizon at the room's own eye height. The room, its light and its furniture are the same. They stay
  marked "AI concept visual".
- The buildings behind the glass are checked against the map. In the balcony views (D53) some towers were only filling or
  stood a few degrees out of place. For the room pictures the skyline side was rebuilt: every tower stands in the direction
  and at the height that its OpenStreetMap outline gives from that floor, compared with photographs taken from Port City in
  2022 and 2024. Invented towers were taken out; Cinnamon Life, Capitol TwinPeaks, Iceland Residencies, The Emperor,
  Crescat, Monarch and Grand Hyatt were added; Shangri-La and One Galle Face were moved to their own places. Rule from now
  on: no building goes into a view unless it is on the map at that place. Map data © OpenStreetMap contributors (ODbL).
- Known limits: the facades of the added towers are drawn, so their outline, place and height are right but not every
  window; heights the map does not give are estimated. The
  reflections on the floor and in mirrors are those of the first picture; the short AI films that walk through a room still
  show the outside they were made with.
- **The balcony views of the marina side (155) have the same corrected skyline** (all five day views and three evening
  views, levels 3 to 22). The names moved with the buildings, Cinnamon Life and Grand Hyatt got one, and the view opens a
  little further to the right, on the middle of the skyline. The round tower behind the wing on the garden side is not on
  the map because it is not built: it is the neighbour that page 28 of the brochure shows across the road.

## D56 — All 34 home floors drawn again and compared with the brochure one by one
Every floor of every home type (30 types; Penthouse 03 and 09 have three floors each) was drawn again from the plan's own
lines and laid beside its brochure page on a metre grid: walls, doors, windows, kitchens, bathrooms, beds, balconies, pools.

- The room marks are placed from the same plan, so a mark is always inside its room.
- The furniture is a suggestion and follows the plan. Small differences that stay: a sofa may show two cushions where the
  plan has three, a double sink is drawn as one, air-conditioning units can be a little off on the ledge, a curved outdoor
  sofa is drawn as an L, and folding windows are drawn closed.
- On the picture of a whole three-floor home the glass over the double-height living room is clear, so one sees the room below.
- The home is never covered by its own list of rooms: `CutawayViewer` measures the list and keeps the picture (and the film
  before it) above it, on a phone and on a computer. The sheet round the home darkens with the day-to-night slider. A room's
  name that would be cut off at the edge goes to the other side of its mark.
- What the brochure itself leaves open, and the developer has to say: the floors 4A, 4B and 3B are printed on up to level 20,
  where penthouses are shown too; 4A1 is printed for levels 18 to 22 although Penthouse 06 stands there on the plate; small
  differences in printed areas (822/823 and 3,000/2,999 ft²).

## D57 — The tag on AI-made pictures reads "Concept"

- The owner asked for the shorter word. The tag "AI concept visual" now reads "Concept" in the Studio, on the buyer's page and in
  the brochure. The sentence under each view still says that it is not a photograph, the brochure explains the word in its small
  print, and `ai_generated` stays on every record, so nothing is shown as a real photograph.

## D58 — The big screen led from a phone, the buyer's hearts and the thank-you message

- **Big screen.** One screen (a television or a laptop) opens "Big screen" in the Studio and shows a square and a six-letter code;
  the salesperson's phone scans or types it and leads. The screen draws the same Studio itself: only what is on show travels
  (`property/big_screen.py`, `studio/bigScreen.ts`), never a picture of the phone. The server passes on a fixed list of
  fields and drops everything else, so the guide, notes, buyer lists and forms cannot reach the screen. Prices stay off it until
  "Prices" is pressed, whatever the phone shows. "Hold" lets the salesperson look something up while the screen stands still.
- Both sides must be signed in with access to the homes, and the state lives in the cache for twelve hours only. Another
  colleague may take over a code when its phone has been silent for five minutes. No outside service and no running cost.
- **Hearts.** A home is marked in the Studio as one of the buyer's favourites, or by the buyer on their private page. On the
  page the heart is kept on the Buyer Link (`favourites`) and shown to the sender in the list of links and in My Workspace. A signed-in
  colleague looking at the page changes nothing, and the page behind a printed QR code has no hearts because nobody is known there.
- **Thank-you.** Finishing a meeting writes a message from the client sheet: the homes liked, the next step and, by one tap
  each, the prices and the buyer's private page (`src/thankYou.ts`). Demo prices are off at first and are called demo prices. Homes
  sold since are left out. The salesperson reads, changes and sends it from their own WhatsApp or mail; the app sends nothing, and
  only "I have sent it" closes the follow-up. Someone who asked not to be contacted gets no message. The homes opened
  during the meeting are kept on the client sheet (`looked_at`), also those not liked.

## D59 — The family page: the buyer asks the people who decide with them

- The buyer opens it on their own page and may close it again. It shows the same homes and never a price. Its address begins with
  `f.` and carries its own signature, so nobody gets from it to the buyer's page (`property/family.py`).
- Each person gives a name, "Love it", "Maybe" or "Not for me" and a short word, once for each home, and may change it. The buyer,
  everyone with the page and the salesperson read it, and the page says so before anything is sent. The buyer may take any opinion
  away, a person only their own. At most twelve people. No visits, hearts or hold requests from there.
- A person is known by a random word their own browser keeps; only its hash is stored, beside this one link. Several people may
  answer on one phone, each with their own word.
- Closed and opened again, the page has the same address, and the buyer is told so.

## D60 — "Ask to hold this home"

- The buyer asks on their page, for one home at a time. Asking holds nothing: the page says that the home is still on sale until
  somebody answers. The salesperson hears of it in the bell, in My Workspace and on the Management Panel (`sales_pipeline/hold.py`).
- Whoever may make a reservation answers in Sales Pipeline, "Hold requests". Agreeing makes an ordinary Reservation (seven days are
  offered, thirty at most), with the same lock that stops two buyers from having one home. "Held" on the buyer's page is read from
  that reservation, so it ends when the reservation ends. A buyer who is not a customer yet becomes one, and the person who agrees picks the group.
- The answer names the home that was on the screen, and is refused if the buyer has moved to another meanwhile.
- The buyer is found by phone number, as for a visit. Where that number is on record for another name, the home is not reserved until
  somebody says whom it is for: the person on record, or the buyer as a new customer.
- Requests for a hidden project are still listed, because its buyers keep their pages (D49).
- Nothing is paid on the page, and no message goes out by itself: a message is ready for the salesperson's own WhatsApp.

## D61 — The interest map

- `property/interest.py` reads what is on record already: homes looked at on private pages, hearts, family opinions, meetings, visits
  and hold requests. It counts buyers, not clicks, and a buyer with a page and a meeting is one buyer. People who scan a printed
  code are unknown, so they are counted apart. Colleagues looking at a page are not counted.
- One line is kept for each home, page and day (`Home Look`), only for this map, and the buyer's page says that it is seen which homes are looked at.
- The map can show an example while there are no buyers. It is made in the browser from the real homes, says "Example, not real buyers" and is stored nowhere.
- A visit counts for the home it was booked for, whoever booked it, also when the buyer asked to see all homes of their page.
- The names behind a home are only those the person may read; the others are a number.

## D62 — The practice room

- Four made-up buyers, eight turns each: greeting, understanding, who decides, showing, three worries from the project's own
  answers to objections, and the next step. The salesperson speaks or types (`src/practice.ts`).
- Fixed rules from the sales playbook read the answer: did it hear the buyer first, end with a question, promise nothing, name a day.
  It is not AI, is not called AI and costs nothing. The buyer's voice and the listening are the browser's own (as in D46).
- Only the best result is kept, in the person's own browser. A manager does not see it: people practise freely when nobody watches.

## D64 — Leave and attendance

- Built on HRMS's own records (Leave Type, Leave Allocation, Leave Application, Holiday List, Attendance), with HRMS counting the days
  (`prime_os/leave.py`, `leave_desk.py`). Our screens add the plain words, the rules below and one place to answer.
- Three things have to be entered by HR before anybody can ask: the company's working week and holidays, the days each person has, and which
  account a person signs in with. None of these is invented. For holidays the free `holidays` library offers a list to check against the
  official one; where it has none for a year the screen says so.
- Whoever answers a person's leave is chosen by HR; nobody chosen means HR answers. Nobody approves their own leave, somebody in HR
  included; only where one person is the whole of HR and nobody is chosen for them may they enter their own, or they could never have any. A "no" and a leave called off need a word why, and the person reads it. News goes to the bell; no email is sent.
- ERPNext gives whoever is joined to a sign-in its Employee role, which by itself reads every staff record and payslip, and shuts the person
  into one company. Joining here does neither (`prime_os/staff.py`): our screens need no such role. If somebody is given it by hand, they
  see their own record and nobody else's; the HRMS reports open to that role are kept for HR, and the framework's search, staff chart and
  name picker ask for each record.
- "Who is away" is for everybody in the companies they may see, with names and days only. The kind of leave and the note are for the person,
  whoever answers and HR.
- HRMS's ready kinds of leave count the Sundays inside a leave. Where no leave has been given yet they begin without that; HR chooses for
  each kind under HR, Leave days.
- Leave over the New Year is asked for in two parts, one for each year's days (HRMS keeps them apart).
- Attendance is marked by HR or by whoever answers for the people, up to 62 days back. A day is never marked by itself: "not marked" is
  shown as it is, not as absent.
- Trying leave on the sample staff does not hold up taking the sample data away: those days go with the made-up person.

## D63 — Payment reminders

- Collections has a "Reminders" tab: one line for each buyer's payment plan, not one for each instalment, so that a buyer with three
  late instalments gets one message (`prime_os/reminders.py`). It asks for what is late or due today; only when nothing is, for what falls
  due within seven days.
- The message is begun by fixed rules (`src/paymentMessages.ts`) and sent by a person, from their own WhatsApp or mail. Nothing goes out by
  itself, no AI is asked and nothing is paid. Automatic WhatsApp messages cost money for each one and need the owner's approval first.
- "Reminded" is written down in `Payment Reminder`, with who, when, how, and the day the buyer said they would pay. A buyer who was reminded
  is left in peace for five days; one who gave a day, until that day; a call without an answer comes back the next day.
- A promise is kept for each instalment it was about, and ends when that is paid or put off. An instalment that comes due later is asked for
  alone, while the day agreed for the other one is waited for. A day given after the message was sent is written down with "They answered".
- A day that has passed with the money still owed puts the buyer first on the list and is a check on the Management Panel ("Promises to
  pay"): the person who wrote it down is told, and the finance managers after them.
- Whoever may read a payment plan (sales and finance) sees the buyer's number for this list and may write a reminder down. Receiving the
  money stays with the finance roles.
- Buyers of a hidden project are still listed: they owe their instalments all the same.

## D65 — Receipts on expenses, and budgets

- A receipt is an ordinary private attachment on the Journal Entry or Payment Entry (`accounts_desk/receipts.py`), so whoever may open the
  entry may open it and nobody else. The photo is made smaller in the browser before it is sent (2,200 pixels on the long side), which keeps
  it readable and a tenth of the size. An expense is posted first and its photo added after: a photo that fails never undoes a posting, and
  the entry opens so that it can be added again.
- Once an entry is posted its papers are evidence: only someone with full access to Accounts takes one off, and ERPNext writes that in the
  entry's history. On a draft, whoever added it may. The rule is on the File itself (`has_permission` for deleting, `validate` for moving),
  so ERPNext's own screens keep it too. It is not in `on_trash`: by then the picture is already gone from the disk.
- A receipt is never demanded. The health check lists the expenses of the last 90 days that have none, as work waiting, not as an error.
- A budget is an ERPNext Budget (`accounts_desk/budgets.py`). "The whole company" is the company's top cost centre; the other choice is one
  project. A change cancels the old budget and posts another, so what was agreed before can be looked up.
- By default a budget that is passed only says so. "Do not let it be posted" makes it a limit (`primeos_limit`), chosen for each one because
  it stops supplier bills and stock entries on that account too. The limit is checked by us on every ledger line (`check_limit`), not by
  ERPNext's "Stop": that one adds up only the branch the line is for, so two branches could each spend the whole of it, and it refuses
  even an entry that takes a cost back. A budget made in ERPNext with its own "Stop" still works as ERPNext does it.
- Purchase orders are not counted against budgets here.
- Only someone with full access to Accounts (Accounts Manager) sets a budget. Everyone in Accounts sees how each one stands: they already
  see every figure behind it.
- An expense can name the project it was for, so that a project's budget counts it.

## D66 — A project's public page, and which advert brought the buyer

- The page (`/prime-os/see/<project>`) is closed until a sales manager opens it on the Marketing screen. It needs no sign-in, so it says
  only what a brochure says: no price, no home numbers, and nothing about which homes are sold or left. A hidden or cancelled project's
  page is closed whatever its setting.
- Search engines are told to stay away until somebody switches that on, and it cannot be switched on for sample data. The link still opens
  for whoever has it.
- An enquiry becomes a Lead, with a Requested site visit when a day was chosen. Somebody who writes twice is one lead: the phone number
  decides. The page never says that a number is already known.
- Each advert has its own link (Marketing Link, a short random code). The first advert that brought a buyer keeps them, for 90 days in
  their browser and for good on the lead. A person the team already knew is not counted for an advert.
- Results are counted from the records (leads, visits, reservations, agreements), never typed in, and count buyers, not records. A viewing
  counts once the team has agreed it. "Opened" is one visitor once a day, and a signed-in colleague is not counted.
- Nothing is kept about a visitor but their browser's own memory of the advert's code. No cookies for advertising and no outside tracker.
- A link that is put away still works and still counts: it may be printed on something.

**After the review:**
- Somebody is known by the phone number alone, not by an email address anybody could type. What a visitor writes is kept
  without the signs a web page is made of, with the name, phone and email they gave.
- Requests are limited by place (100 an hour, so a hall behind one Wi-Fi is fine), by phone (8 a day) and by project
  (400 a day). When 200 visits already wait, the visitor becomes somebody to call.
- Asking for a call afterwards leaves the visit they had asked for, and the note says so.
- The totals on the Marketing screen count the links put away too.
- A home held or quoted in the Studio for a phone number we know belongs to that lead, so the sale is counted to the
  advert that brought them.

## D67 — A home offered to one buyer, on a page of their own

- An offer (`Home Offer`, `property/offer.py`) is a private page (`/prime-os/offer/<token>`): the home, its view, the price, the payments by
  date and the day until which it stands. The buyer says yes, or asks something first. It goes with a Buyer Link, which gives it the
  pictures, the walk through the home and the salesperson to answer to; when that link closes, the offer closes.
- The price is the list price, or that of a quotation whose discount is settled. Nobody types it. What was offered is written down once and
  does not change when the price list does; the team's list says when the two differ.
- **A demo price, or a sample home, is never offered.** A colleague can look at an example of the page, which is kept nowhere.
- Saying yes sells nothing and holds nothing: it becomes a Hold Request (D60), which somebody who may reserve homes agrees to or not. The
  buyer can think again until then. A home may be offered to two buyers; the first whose yes is agreed to has it, and the other's page says
  that the home is no longer on offer.
- What the page says is read from the reservation each time, not from the offer. An offer that no longer stands shows no price.
- An offer stands 1 to 60 days, 14 unless chosen, and never longer than its quotation. Nothing is sent by the app.
- The price on the page is kept: the agreement for a home held on the buyer's yes may be drawn up at it, even when the price list or the
  quotation's day has moved on since. Asking for the home on the page of the walk is a yes to the offer too.
- A quotation written before the list price changed is not offered; it is written again. One on its last day can be offered for that day.
- Where the home is no longer free and we cannot tell whom it went to, the page says only that, not that somebody else has it.
- What a chat shows of the link has neither the buyer's name nor the price.

## D68 — One top department for the whole site

ERPNext hangs a new company's departments under the first department that has nothing above it, and refuses when that one belongs to
another company. Where each company had its own top department, no further company could be added. The patch
`one_top_department` puts one that belongs to no company above them all; no department is renamed or removed.
