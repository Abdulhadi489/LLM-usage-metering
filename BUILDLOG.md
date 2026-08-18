# Build log — honest record of AI assistance

The brief's rule: use AI freely, but log where it helped, where it was wrong,
and what you changed. At the demo you'll be asked to explain 2-3 specific
lines picked at random — "the AI wrote it" is not an acceptable answer, so
make sure you actually understand each entry below before logging it.

Format per entry:
```
### <date> — <what you were building>
- AI helped with: ...
- What was wrong / had to change: ...
- What I changed it to, and why: ...
```

---

### 2026-08-10 — Phase 1: design doc + project skeleton
- AI helped with: drafting the initial schema (tenants, subscriptions,
  usage_events, processed_webhook_events), the API surface, and the folder
  layout, based directly on the capstone brief's requirements.
- What I changed / need to verify: _(fill in once you've read DESIGN.md end to
  end — e.g. did you agree with putting plans in config instead of a table?
  Did you agree with the calendar-month quota simplification? Write your own
  reasoning here, not just "looks good".)_

### 2026-08-11 — Phase 2: core billing logic
- AI helped with: writing the SQLAlchemy models, the idempotency logic in
  meter_service.py (check-then-insert plus a database UNIQUE-constraint
  fallback for race conditions), the quota boundary math in
  quota_service.py, and the pytest suite covering both.
- Deviation from Phase 1 design: usage_events no longer has a `cost_cents`
  column — cost isn't computed until Phase 4, so storing it now would be
  premature; GET /usage will compute cost at query time instead.
- Design decision I need to be able to explain at demo: Free-plan-exceeded
  returns 402 (there's a real fix — upgrade), Pro-plan-exceeded returns 429
  (no in-app fix this month; overage billing is a stretch goal). Both use an
  inclusive limit — usage AT the limit succeeds, the next unit is rejected.
- Verified myself: ran `pytest -v` — 10/10 passed. Also ran the server
  manually and replayed the same Idempotency-Key twice with curl to see the
  duplicate:true response and confirm /usage stayed at 1, not 2.

### 2026-08-11 — Phase 3: Stripe integration
- AI helped with: billing_service.py (Checkout session creation, webhook
  signature verification via stripe.Webhook.construct_event, the dedupe
  check against processed_webhook_events, and the handlers for
  checkout.session.completed / customer.subscription.updated / .deleted),
  the webhook router, and the test suite that signs its own fake Stripe
  events locally with HMAC-SHA256 (Stripe's own algorithm) so signature
  verification can be tested without a real Stripe account or network call.
- Refactored during this phase: pulled the duplicated `get_tenant_or_404`
  out of usage.py into a shared app/routers/deps.py, since billing.py's new
  /billing/checkout endpoint needed it too.
- Design decision I need to be able to explain at demo: subscription sync is
  a simple two-state rule — Stripe status "active" -> tenant.plan_id="pro",
  anything else (past_due, canceled, unpaid) -> "free". No partial/grace-
  period state in core scope.
- Verified myself: ran `pytest -v` — 17/17 passed on the first run, no bugs
  this time. Specifically checked: forged signature -> 400 + plan
  unchanged; same event id replayed -> processed once, second call returns
  "ignored_duplicate"; checkout.session.completed flips Free -> Pro;
  subscription.deleted and subscription.updated(past_due) both flip back
  to Free.

### 2026-08-12 — Phase 4: cost calculation
- AI helped with: cost_service.py's token pricing math (folding reasoning
  tokens into the output-rate bucket before pricing, keeping categories
  priced separately rather than summed-then-priced-once), wiring cost
  fields into GET /usage, and the pinned pricing test suite.
- Documented assumption: exact pricing numbers aren't given in the brief
  (only the qualitative rules) — pinned $3/1M input, $0.75/1M cached input,
  $15/1M output (reasoning billed at this same rate) in config.py.
- Bug I introduced and had to fix in my OWN TEST (not the app): first
  version of test_usage_endpoint_reports_pinned_ai_token_cost used 6.2M
  total tokens for a Free-plan tenant, which exceeds even the PRO plan's
  5M/month quota — so /generate correctly rejected it and cost came back
  as 0. The app was right; my test data was unrealistic. Fixed by scaling
  the token amounts down and switching the tenant to Pro first. Good
  reminder that a failing test isn't automatically a bug in the code under
  test — check the test's own assumptions first.
- Cleaned up a rough edit while wiring GET /usage: first draft used
  `__import__(...)` inline instead of a normal import at the top of the
  file. Caught it before running anything and fixed it immediately —
  leaving it in would have been the kind of thing I couldn't defend if
  asked about it at the demo.
- Verified myself: ran `pytest -v` — 28/28 passed after the fix.

### 2026-08-13 — Alembic migrations (shared requirement #4)
- AI helped with: `alembic init`, wiring alembic/env.py to import our
  Base.metadata and reuse the app's own DATABASE_URL from .env (instead of
  the placeholder alembic.ini normally ships with), and generating the
  initial migration via `alembic revision --autogenerate`.
- Real change verified, not just generated: ran `alembic upgrade head`
  against a completely fresh app.db, then inspected it directly with
  `PRAGMA table_info` / sqlite_master — confirmed all 4 tables exist with
  the exact columns from models.py, INCLUDING the
  `uq_tenant_idempotency_key` UNIQUE constraint (the actual idempotency
  guarantee) and both indexes on usage_events.
- Removed `Base.metadata.create_all()` from app/main.py and app/seed.py —
  migrations are now the one real source of truth for schema, not a dev
  shortcut running silently alongside them. Updated capstone.yaml's `run`
  command to `alembic upgrade head && uvicorn ...` so the evaluator's
  single boot command still works with no schema drift.
- End-to-end proof: deleted app.db, ran `alembic upgrade head`, ran
  `python -m app.seed`, then queried the resulting DB through the actual
  FastAPI app (not a shortcut) — GET /usage returned the seeded tenant's
  995/1000 API calls correctly. Also re-ran the full pytest suite
  afterward: still 28/28 passed, confirming the removal of create_all()
  didn't break anything (tests build their own throwaway schema directly
  in conftest.py, independent of migrations, which is normal practice).

### 2026-08-13 — Manual Stripe end-to-end verification
- Set up a real Stripe test account: API key, Pro product/price, Stripe CLI
  forwarding webhooks to localhost.
- Debugged two real issues myself along the way, with help working through
  the tracebacks: an environment variable silently overriding .env's
  STRIPE_SECRET_KEY (python-dotenv doesn't override a variable already set
  in the shell — fixed by restarting in a clean terminal), and mixing up a
  Stripe Product ID (prod_...) with the Price ID (price_...) the Checkout
  API actually needs.
- Ran the full flow live: created a tenant -> called POST /billing/checkout
  -> got a real Stripe-hosted Checkout URL -> paid with test card
  4242 4242 4242 4242 -> webhook received and signature-verified by
  /webhooks/stripe -> tenant flipped from Free to Pro. Confirmed via
  GET /usage showing plan=pro, api_calls_limit=50000 (up from 1000),
  and total_cost_cents=4900 — matching the $49 Pro price exactly.
- This is the one item in the Definition of Done that automated tests
  couldn't fully prove on their own (mocked Stripe calls in test_checkout.py
  don't touch the real network) — now verified for real, live, not mocked.