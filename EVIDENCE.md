# Evidence — one proof per Definition-of-Done box (brief § 6)

Paste real command output / test names / curl transcripts as each box is done.
A claim with no evidence pasted below counts as not done.

## Metering
- [ ] A billable action creates exactly one usage event, even under retries.
      Evidence:
- [ ] A test proves double-counting cannot happen.
      Evidence:

## Quotas
- [ ] Usage checked against plan; over-limit requests rejected.
      Evidence:
- [ ] Responses carry correct status codes (429 / 402) with a clear message.
      Evidence:

## Cost calculation
- [ ] Monthly usage rolls up into a cost figure per tenant.
      Evidence:
- [ ] AI token pricing handles cached input, reasoning, and output correctly.
      Evidence:
- [ ] Pricing constants pinned in config and covered by tests.
      Evidence:

## Stripe integration
- [ ] Subscription checkout works end-to-end in Stripe test mode.
      Evidence:
- [ ] Webhooks verify signatures, ignore duplicates, update tenant plan/status.
      Evidence:

## Data model, tests & docs
- [ ] tenants, plans, subscriptions, usage events; tenant data isolated.
      Evidence:
- [ ] Tests cover: dup usage, quota boundaries, cost calc, bad webhook sig,
      dup webhook.
      Evidence:
- [ ] README + architecture diagram + setup instructions; submission pack present.
      Evidence:
