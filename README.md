## Demo video of Capstone
https://drive.google.com/file/d/1J75RpkCcD0UUi7ZEQcXFSaozjTiDf6xW/view?usp=drive_link

# Usage Metering & Billing Engine

FlyRank Internship — Backend Track Capstone.

## What this does
_TODO (fill in after Phase 2): one paragraph on what the system does — usage
metering, quota enforcement, cost calculation, Stripe subscription sync._

## Architecture
_TODO: paste/link the diagram from DESIGN.md § 4 here._

## Setup (from a clean machine)
_TODO once Phase 2 code exists:_
```
git clone <this repo>
cd flyrank-capstone-metering-billing
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in real Stripe TEST keys
uvicorn app.main:app --reload
```

## Seed data
_TODO: one command to create a demo tenant near its quota._

## Running tests
```
pytest -v
```

## Limitations (honest, on purpose)
- No invoicing, proration, or overage billing (out of core scope — see DESIGN.md).
- No real AI model is called; token counts are simulated in the request body.
- Quota resets on the calendar month, not a rolling 30 days.
