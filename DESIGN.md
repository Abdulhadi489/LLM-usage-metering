# Design Doc — Usage Metering & Billing Engine

## 1. Problem
Every tenant (customer org) performs billable actions (API calls, AI token usage).
The system must, for each tenant:
1. Record usage exactly once per action, even if the client retries the request.
2. Block usage once a tenant exceeds their plan's monthly quota, with a clear
   status code explaining why.
3. Convert usage into an accurate cost figure, correctly pricing the different
   AI-token categories.
4. Keep the tenant's plan (Free/Pro) in sync with Stripe, using verified,
   deduplicated webhooks — Stripe test mode only, $0, no real money.

## 2. Data model

Plans (Free / Pro) are **not** a database table — they're pinned constants in
`app/core/config.py`. There are only two of them, they don't change per tenant,
and "pin the pricing/quota constants in config, cover with tests" is an explicit
requirement — a config dict is simpler and more honest than a table with two rows.

### `tenants`
| column | type | notes |
|---|---|---|
| id | UUID, PK | |
| name | text | |
| plan_id | text | `'free'` or `'pro'` — which plan config applies |
| created_at | timestamp | |

### `subscriptions`
One row per tenant, mirrors Stripe's view of the world. Never trust local state
over a verified webhook.
| column | type | notes |
|---|---|---|
| id | UUID, PK | |
| tenant_id | UUID, FK → tenants, unique | one active subscription per tenant |
| stripe_customer_id | text, nullable | set after first Checkout |
| stripe_subscription_id | text, nullable | |
| status | text | `active`, `canceled`, `past_due`, or `none` (Free, never paid) |
| updated_at | timestamp | |

### `usage_events`
The append-only ledger. Never updated or deleted, only inserted.
| column | type | notes |
|---|---|---|
| id | UUID, PK | |
| tenant_id | UUID, FK → tenants | indexed |
| idempotency_key | text | client-supplied |
| usage_type | text | `'api_call'` or `'ai_tokens'` |
| quantity | int | count for `api_call`; total tokens for `ai_tokens` (used for quota check) |
| input_tokens | int, nullable | only for `ai_tokens` |
| cached_input_tokens | int, nullable | only for `ai_tokens` |
| output_tokens | int, nullable | only for `ai_tokens` |
| reasoning_tokens | int, nullable | only for `ai_tokens` |
| cost_cents | int | computed cost of this single event, stored so /usage never recomputes history |
| created_at | timestamp | indexed — used for "this calendar month" rollups |

**Unique constraint on `(tenant_id, idempotency_key)`.** This one line of schema
*is* the idempotency guarantee — the database itself refuses a duplicate insert,
so the guarantee holds even under concurrent requests, not just sequential ones.

### `processed_webhook_events`
Dedupe table for Stripe webhooks (Stripe *will* send the same event more than
once — that's documented behavior, not a bug).
| column | type | notes |
|---|---|---|
| stripe_event_id | text, PK | e.g. `evt_1N...` |
| event_type | text | |
| processed_at | timestamp | |

**Quota period:** calendar month (UTC), computed from `usage_events.created_at`.
This keeps Free-tier tenants (who never touch Stripe) and Pro tenants on one
simple rule, instead of needing Stripe's `current_period_start/end` for
everyone. Documented here as a deliberate simplification, not an oversight.

## 3. API surface

| Method & path | Purpose | Notes |
|---|---|---|
| `POST /tenants` | Create a tenant, defaults to Free plan | seeding/demo helper |
| `POST /generate` | The one dummy billable endpoint | header `Idempotency-Key` required; body says `api_call` or `ai_tokens` + amounts |
| `GET /usage/{tenant_id}` | Rollup: used vs limit vs cost, this month | |
| `POST /billing/checkout` | Create a Stripe test-mode Checkout session for Free→Pro | returns a redirect URL |
| `POST /webhooks/stripe` | Stripe webhook receiver | verifies signature, dedupes, updates `subscriptions` |

## 4. Layer sketch

```
routers/          HTTP only: parse request, call a service, shape the response.
  usage.py            /generate, /usage/{id}
  billing.py          /tenants, /billing/checkout
  webhooks.py          /webhooks/stripe

services/          All business rules. No FastAPI, no SQL here directly.
  meter_service.py     record usage, idempotency check
  quota_service.py     "is this tenant over their limit?"
  cost_service.py      usage -> cost_cents, token pricing rules
  billing_service.py   Stripe Checkout + webhook handling

db/                Data access only.
  models.py            SQLAlchemy table definitions
  database.py           engine/session setup

core/
  config.py            plan quotas, pricing constants, env settings
```

Swapping SQLite for Postgres later = change one connection string in
`db/database.py`. Nothing above it needs to know.

## 5. Explicit non-goal
No invoicing, proration, or overage billing in the core scope (they're listed
stretch goals). No real AI model is called anywhere — token counts are
provided directly in the request and simulated.
