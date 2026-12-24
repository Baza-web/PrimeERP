# Phase 0: the sales playbook inside the AI Studio

Source: "Prime Marina sales pitch playbook", 10 December 2026, 6 pages. This was the study. All six parts are now built (DECISIONS D45 and D46).

## Answer

Yes, it can be used. The playbook is rules, questions and set answers, so it works without any paid AI. About half of
its steps already have a tool in the Studio or the CRM. What is missing is the thread that joins them: one guided
meeting that remembers what the buyer said, shows the homes that fit, and saves the client sheet.

## Stage by stage

| Stage | What the system has today | What is missing |
|---|---|---|
| 1 Prepare | Live inventory, price list, floor plans, brochure page, film | A one-page brief before the meeting: who the buyer is, homes still open, checklist |
| 2 Greet | "Welcome a buyer" opening with their name | Opening questions at hand |
| 3 Understand | Nothing | The 8 questions, with one-tap answers and a note |
| 4 Capacity | Budget slider in "Find my home" | Payment, funding and purpose questions; the budget band |
| 5 Present | Find my home, compare, view by floor, walkthrough, payment plans | Homes chosen from the buyer's answers, with the reason said |
| 6 Questions | Nothing | Set answers, each one approved by a manager before it can be used |
| 7 Close | Hold, quote, choose a payment plan | One home and one backup, a summary in the buyer's words, KYC checklist |
| 8 Follow up | Share by WhatsApp or email, visit booking, "New enquiries to follow up" alert | Same day, 24 hours, day 3 and weekly tasks made by themselves |
| Client sheet | Lead (name, phone, project) | 11 fields filled by the meeting itself |

## What to build

1. **Meeting guide** in the Studio. A side panel only the salesperson sees, on a phone or beside the screen. It walks
   through the stages; answers are taps, not typing. It never shows while presenting full screen.
2. **Client sheet on the lead.** Saved from the meeting, so nobody fills in a form afterwards.
3. **Homes that fit.** Purpose, band, bedrooms, view and floor pick up to three homes and one backup from what is
   really available, and say why each fits.
4. **Answers to objections.** The playbook's eight, editable by a manager. One without a confirmed fact says "Not
   confirmed yet: promise a written reply within 24 hours" and makes that task.
5. **Follow-up tasks** on the Management Panel: same day, 24 hours, day 3, weekly.
6. **For managers:** which stage meetings stop at, the commonest concerns, hot leads with no next step.

Order: 1, 2 and 3 together (the useful core), then 4 and 5, then 6.

## Rules it should follow

- Hot, warm or cold is set by plain rules (timeline, funding, next step agreed) and the salesperson can change it.
- Nationality is recorded for paperwork only. It never changes the homes, the price or the lead's temperature.
- The buyer's screen never shows the band, the notes or the temperature.
- "Limited units" is said only with the true number still open. Demo sales never count.
- Rent, occupancy and growth figures appear only once the developer has approved them.

## What must be settled first

| Point in the playbook | What we found | Needed |
|---|---|---|
| "550 units", "337 of 550 reserved" (press, June 2026) | The brochure's plans give 653 homes in PRIME OS | The right total and today's reservations |
| Prices USD 300,000 to 5 million | Demo prices run from about USD 275,000 to 3.2 million | The real price list |
| Bands: 2–3 bedrooms at USD 800k–2M | At demo prices all 3-bedroom homes fall under 800k; 157 one-bedroom homes fall under 300k, below every band | Bands set from the real list, not fixed in the software |
| "Protects against rupee depreciation", "last marina plot" | Sales claims from the press | The developer's agreed wording |
| Lease term, Airbnb rules, tax, visa, resale | The playbook itself says to confirm them | Written answers from the developer or Port City |
| "Better upfront = better price" | Discounts in PRIME OS wait for a manager's approval | A discount table per payment plan, or keep the approval |
| Handover date | None in the brochure data | The official timeline |

Building can start before these are settled: every unconfirmed answer simply shows as not confirmed.

## Cost

None for the six parts above. Later options that would cost money each month, and need approval first: AI that writes
the summary from a voice note, and automatic WhatsApp messages.
