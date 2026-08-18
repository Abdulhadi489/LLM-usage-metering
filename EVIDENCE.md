# Evidence — one proof per Definition-of-Done box (brief § 6)

Paste real command output / test names / curl transcripts as each box is done.
A claim with no evidence pasted below counts as not done.

## Metering
- [x] A billable action creates exactly one usage event, even under retries.
      Evidence: `pytest tests/test_idempotency.py -v` — see below.
- [x] A test proves double-counting cannot happen.
      Evidence:
      ```
      tests/test_idempotency.py::test_same_idempotency_key_records_exactly_once PASSED
      tests/test_idempotency.py::test_retrying_five_times_still_counts_once PASSED
      tests/test_idempotency.py::test_different_idempotency_keys_record_separately PASSED
      tests/test_idempotency.py::test_missing_idempotency_key_is_rejected PASSED
      ```
      Live curl proof (same Idempotency-Key sent twice):
      ```
      1st: {"event_id":"21621cac-...","duplicate":false}
      2nd: {"event_id":"21621cac-...","duplicate":true}   <- same event_id
      GET /usage -> api_calls_used: 1                      <- not 2
      ```

## Quotas
- [x] Usage checked against plan; over-limit requests rejected.
      Evidence: `pytest tests/test_quota.py -v` — 6/6 passed (see below).
- [x] Responses carry correct status codes (429 / 402) with a clear message.
      Evidence:
      ```
      tests/test_quota.py::test_just_under_limit_is_allowed PASSED
      tests/test_quota.py::test_exactly_at_limit_is_allowed PASSED
      tests/test_quota.py::test_one_over_limit_is_rejected_with_402_on_free_plan PASSED
      tests/test_quota.py::test_pro_plan_over_limit_returns_429 PASSED
      tests/test_quota.py::test_ai_tokens_quota_sums_all_four_categories PASSED
      tests/test_quota.py::test_unknown_tenant_returns_404 PASSED
      ```
      Live curl proof (Free plan, limit 1000): call #1000 -> 200, call #1001 ->
      `402 {"detail":"Free plan limit of 1000 api_call reached (1000/1000 used
      this month). Upgrade to Pro for higher limits."}`

## Cost calculation
- [x] Monthly usage rolls up into a cost figure per tenant.
      Evidence: `GET /usage/{tenant_id}` returns `plan_monthly_price_cents`,
      `ai_token_cost_cents`, `total_cost_cents`. Tested in
      `test_free_plan_zero_usage_costs_only_the_flat_price` and
      `test_pro_plan_zero_ai_usage_costs_just_the_49_dollar_flat_fee`.
- [x] AI token pricing handles cached input, reasoning, and output correctly.
      Evidence: `pytest tests/test_cost.py -v` — 11/11 passed:
      ```
      test_one_million_input_tokens_costs_300_cents PASSED
      test_one_million_cached_input_tokens_costs_75_cents PASSED
      test_one_million_output_tokens_costs_1500_cents PASSED
      test_cached_input_is_cheaper_than_regular_input PASSED
      test_reasoning_tokens_are_billed_at_the_output_rate PASSED
      test_reasoning_and_output_combine_into_one_output_priced_bucket PASSED
      test_mixed_category_pinned_total PASSED
      test_categories_are_not_simply_summed_then_priced_once PASSED
      test_free_plan_zero_usage_costs_only_the_flat_price PASSED
      test_pro_plan_zero_ai_usage_costs_just_the_49_dollar_flat_fee PASSED
      test_usage_endpoint_reports_pinned_ai_token_cost PASSED
      ```
- [x] Pricing constants pinned in config and covered by tests.
      Evidence: `app/core/config.py::TOKEN_PRICING_CENTS_PER_MILLION`
      (input=300, cached_input=75, output=1500 cents/1M tokens). Every test
      above asserts an exact pinned cent value, not a range.

## Stripe integration
- [x] Subscription checkout works end-to-end in Stripe test mode.
      Evidence: Full manual run completed 2026-08-13 with real Stripe test
      keys — created tenant, called POST /billing/checkout, paid with test
      card 4242 4242 4242 4242 on Stripe's actual Checkout page, webhook
      forwarded via `stripe listen`, verified and processed by
      /webhooks/stripe. Confirmed via GET /usage:
      ```
      plan: pro
      api_calls_limit: 50000        (was 1000 on Free)
      total_cost_cents: 4900        ($49.00 — the Pro monthly price)
      ```
      Automated coverage (mocked, no live keys needed) also in
      test_checkout.py and test_webhooks.py — 7/7 passed.
- [x] Webhooks verify signatures, ignore duplicates, update tenant plan/status.
      Evidence: `pytest tests/test_webhooks.py -v` — 5/5 passed:
      ```
      tests/test_webhooks.py::test_checkout_completed_flips_tenant_free_to_pro PASSED
      tests/test_webhooks.py::test_forged_signature_is_rejected_and_nothing_changes PASSED
      tests/test_webhooks.py::test_same_event_replayed_is_processed_only_once PASSED
      tests/test_webhooks.py::test_subscription_deleted_downgrades_tenant_to_free PASSED
      tests/test_webhooks.py::test_subscription_updated_past_due_downgrades_to_free PASSED
      ```
      Forged signature -> 400, plan unchanged. Same event id sent twice ->
      second call returns `ignored_duplicate`, not reprocessed.

## Data model, tests & docs
- [x] tenants, plans, subscriptions, usage events; tenant data isolated.
      Evidence: `app/db/models.py`. Plans are pinned config, not a table
      (see DESIGN.md § 2 for why). Every query filters by `tenant_id`.
- [x] Tests cover: dup usage, quota boundaries, cost calc, bad webhook sig,
      dup webhook.
      Evidence: `pytest -v` — 28/28 passed, spanning test_idempotency.py,
      test_quota.py, test_cost.py, test_webhooks.py, test_checkout.py.
- [x] Schema managed as versioned migrations (shared requirement #4).
      Evidence: `alembic/versions/d513f9a46829_initial_schema_*.py`,
      autogenerated from app/db/models.py, includes the
      `uq_tenant_idempotency_key` UNIQUE constraint. Verified by running
      `alembic upgrade head` against a fresh DB, then confirming via
      `PRAGMA table_info` that all 4 tables + the constraint exist exactly
      as modeled — see BUILDLOG.md 2026-08-13 entry for the full trace.
- [x] README + architecture diagram + setup instructions; submission pack present.
      Evidence: README.md has setup (venv, pip install, alembic upgrade
      head, uvicorn), seed instructions, test instructions, and an honest
      limitations section; architecture diagram is DESIGN.md § 4. All 5
      required files present: README.md, capstone.yaml, EVIDENCE.md (this
      file), BUILDLOG.md, .env.example. .env correctly git-ignored.