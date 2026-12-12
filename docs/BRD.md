# PRIME OS — Business Requirements: Open Decisions Log

Per the master specification's own rules ("do not automatically classify an affiliate... as a controlled subsidiary," "validate potential entities against the official company register," "do not hard-code tax rates... without verified effective dates," "when information is missing, document assumptions and identify decisions that require business confirmation. Do not silently invent business rules.") — the items below are **not** assumed or invented. They are tracked here until Prime Group / Prime Lands PLC confirms them. Each blocks a specific later phase, not Phase 0 itself.

| # | Open decision | Blocks | Default if unconfirmed |
|---|---|---|---|
| 1 | Validated legal entity list: parent, subsidiaries, associates, joint ventures, project-specific entities (per company register) | `organization` seed data, consolidated reporting rules | Single confirmed entity: "Prime Lands PLC." Multi-company framework built, but no subsidiary names encoded. |
| 2 | Org chart: departments, divisions, regions, and the actual role list (Group Sales Director, Project Manager, etc.) with reporting lines | `rbac` permission matrix, `workflow` approval chains | Provisional role set built from Section 10.1's listed sales titles + generic admin/finance/HR roles; must be revised before go-live. |
| 3 | Chart of accounts per company; statutory tax rates (VAT, corporate tax, EPF/ETF, stamp duty on property transfers) with effective dates, reviewed by a qualified accountant | `finance` schema seed data, go-live | Finance schema/engine built generically; no rates encoded until confirmed. |
| 4 | Discount approval thresholds per role; commission rule parameters (%, fixed, slab, milestone) per project/role | `sales` discount/commission engine configuration | Engine built as configurable; default policy = zero discount authority until thresholds are set. |
| 5 | Lead-response SLA targets (spec proposes 5 / 30 / 240 minutes as defaults, not fixed rules) | `sales` SLA automation | Spec's proposed defaults, clearly marked editable configuration, not hard business rule. |
| 6 | Target hosting/infrastructure (cloud provider vs. private/on-prem datacenter), environment count, domain | `infra/` setup, deployment | Deferred — does not block application development. |
| 7 | Existing legacy system(s), if any, holding current customers/properties/sales/financial data that must migrate in | Phase 8 data migration plan | Assume none exists (consistent with the empty repository) unless stated otherwise. |
| 8 | Integration credentials and approvals: Meta/Facebook Ads, Google Ads/Analytics, WhatsApp Business API, SMS provider, payment gateway, e-signature provider, banking integration | `integrations` module scope per Phase 7/8 | Build integration *framework* (adapter pattern, credential storage, logs) without wiring a live credential until provided. |
| 9 | Staffing/timeline: who reviews and approves each phase, expected pace | Roadmap dates | No dates committed, per spec's own instruction. |
| 10 | ~~Confirmation to proceed with the recommended stack~~ | — | **Resolved:** pivoted to Frappe Framework + ERPNext + custom `primeos` app, per explicit instruction. Supersedes the original Next.js/NestJS/PostgreSQL plan. |
| 11 | Database engine for the Frappe pivot: MariaDB (Frappe's primary, best-supported) vs. PostgreSQL (the original spec's named preference, secondary/less mature in Frappe) | Phase 1 bench setup | **Resolved:** MariaDB, explicitly confirmed. |
| 12 | Frontend for the Frappe pivot: stock Frappe Desk (generic, conflicts with the spec's "avoid generic admin templates") vs. a custom Vue 3 + frappe-ui app vs. keeping Next.js against Frappe's REST API | Phase 1 frontend scaffold | **Resolved:** custom Vue 3 + frappe-ui app, explicitly confirmed. Stock Desk remains available only for low-traffic internal admin/config screens, not the primary UI. |

## How this log is used
- Items 6, 7, 9 do not block starting Phase 1 (core platform) — defaults above are reasonable and reversible.
- Items 1–5 should be resolved, or explicitly deferred with a documented placeholder, before the modules they block (organization/RBAC seed, finance, sales commission/discount engine) are finished — not before those modules are *started*, since the engines themselves are built to be configuration-driven.
- Items 10–12 are resolved and reflected in `ARCHITECTURE.md` / `DATABASE_ARCHITECTURE.md`.
