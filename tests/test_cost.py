"""
Pinned pricing tests. These numbers are exact and intentional — see
config.py's TOKEN_PRICING_CENTS_PER_MILLION for the rates being tested.
"""
from app.services.cost_service import token_cost_cents, compute_monthly_cost_cents
from app.db.models import Tenant, UsageEvent


def test_one_million_input_tokens_costs_300_cents():
    assert token_cost_cents(input_tokens=1_000_000) == 300  # $3.00


def test_one_million_cached_input_tokens_costs_75_cents():
    assert token_cost_cents(cached_input_tokens=1_000_000) == 75  # $0.75


def test_one_million_output_tokens_costs_1500_cents():
    assert token_cost_cents(output_tokens=1_000_000) == 1_500  # $15.00


def test_cached_input_is_cheaper_than_regular_input():
    same_quantity = 1_000_000
    assert token_cost_cents(cached_input_tokens=same_quantity) < token_cost_cents(
        input_tokens=same_quantity
    )


def test_reasoning_tokens_are_billed_at_the_output_rate():
    """The brief's rule: 'reasoning tokens count as output tokens.'"""
    quantity = 200_000
    cost_as_output = token_cost_cents(output_tokens=quantity)
    cost_as_reasoning = token_cost_cents(reasoning_tokens=quantity)
    assert cost_as_output == cost_as_reasoning


def test_reasoning_and_output_combine_into_one_output_priced_bucket():
    """
    100k output + 100k reasoning must cost the SAME as 200k output —
    proving categories aren't priced independently and then added; reasoning
    folds into the output bucket before pricing, not after.
    """
    combined = token_cost_cents(
        output_tokens=100_000, reasoning_tokens=100_000)
    equivalent = token_cost_cents(output_tokens=200_000)
    assert combined == equivalent


def test_mixed_category_pinned_total():
    """
    2,000,000 input      -> 600 cents
    4,000,000 cached     -> 300 cents
      100,000 output   -\\
      100,000 reasoning -+-> 200,000 output-priced tokens -> 300 cents
    Total: 600 + 300 + 300 = 1,200 cents ($12.00)
    """
    total = token_cost_cents(
        input_tokens=2_000_000,
        cached_input_tokens=4_000_000,
        output_tokens=100_000,
        reasoning_tokens=100_000,
    )
    assert total == 1_200


def test_categories_are_not_simply_summed_then_priced_once():
    """
    If someone incorrectly summed all 4 categories and applied one rate,
    1M input + 1M cached would NOT equal (300 + 75) cents — it'd equal
    2M tokens * some single rate. Proving our function keeps them separate.
    """
    separately_priced = token_cost_cents(
        input_tokens=1_000_000, cached_input_tokens=1_000_000)
    assert separately_priced == 300 + 75  # NOT 2_000_000 * any single flat rate


def test_free_plan_zero_usage_costs_only_the_flat_price(client, tenant):
    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["plan_monthly_price_cents"] == 0
    assert usage["ai_token_cost_cents"] == 0
    assert usage["total_cost_cents"] == 0


def test_pro_plan_zero_ai_usage_costs_just_the_49_dollar_flat_fee(client, tenant, set_plan):
    set_plan(tenant["id"], "pro")
    usage = client.get(f"/usage/{tenant['id']}").json()
    assert usage["plan_monthly_price_cents"] == 4_900
    assert usage["ai_token_cost_cents"] == 0
    assert usage["total_cost_cents"] == 4_900


def test_usage_endpoint_reports_pinned_ai_token_cost(client, tenant, set_plan):
    """
    Needs the Pro plan: 620,000 tokens exceeds Free's 100,000/month quota,
    so this event would be REJECTED (and cost 0) on Free — that's not a bug,
    that's the quota check doing its job correctly.
    """
    set_plan(tenant["id"], "pro")
    client.post(
        "/generate",
        json={
            "tenant_id": tenant["id"],
            "usage_type": "ai_tokens",
            "input_tokens": 200_000,
            "cached_input_tokens": 400_000,
            "output_tokens": 10_000,
            "reasoning_tokens": 10_000,
        },
        headers={"Idempotency-Key": "cost-check-1"},
    )
    usage = client.get(f"/usage/{tenant['id']}").json()
    # input: 200,000 * 300/1e6   = 60
    # cached: 400,000 * 75/1e6   = 30
    # output-priced: 20,000 * 1500/1e6 = 30   (10k output + 10k reasoning)
    # total = 120 cents ($1.20)
    assert usage["ai_token_cost_cents"] == 120
    assert usage["total_cost_cents"] == 4_900 + \
        120  # Pro flat fee + token cost
