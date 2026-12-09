"""Matching tests. All fixtures are synthetic and live only in this file."""

from app.data.matching.device_types import UNCLASSIFIED, brand_of, device_type
from app.data.matching.match import (
    TIER_CANDIDATE,
    TIER_REPLAY,
    TIER_VERIFIED,
    evaluate_pair,
    geo_tier,
    match_all,
    spec_status,
)


def inv(**overrides: str) -> dict[str, str]:
    base = {
        "record_id": "i1", "source_id": "s", "description": "Cisco Aironet 2802 Wireless Access Points",
        "quantity": "216", "condition_class": "unknown", "state": "CO", "location": "AURORA, CO",
        "availability": "current", "item_date": "2026-12-14", "source_url": "u",
    }
    return {**base, **overrides}


def dem(**overrides: str) -> dict[str, str]:
    base = {
        "request_id": "r1", "item_description": "Wireless Access Points And Necessary Software And Licenses",
        "quantity": "100", "state": "OK", "manufacturer_text": "Cisco Systems Or Equivalent",
        "demand_status": "outstanding_per_source", "expiration_date": "2026-12-31", "source_url": "d",
    }
    return {**base, **overrides}


def test_device_type_prefers_cart_over_chromebook() -> None:
    assert device_type("rolling ChromeBook cart") == "charging_cart"
    assert device_type("chromebook Lenovo 20DU") == "chromebook"
    assert device_type("Cisco VOIP Phones 8841") == "voip_phone"
    assert device_type("Drying rack") == UNCLASSIFIED


def test_brand_of_uses_word_boundaries() -> None:
    assert brand_of("Cisco Aironet") == "cisco"
    assert brand_of("chiphp thing") is None


def test_geo_tier_handles_borders_and_distance() -> None:
    assert geo_tier("OK", "OK") == "same_state"
    assert geo_tier("CO", "OK") == "adjacent_state"
    assert geo_tier("CO", "WA") == "distant"
    assert geo_tier("", "WA") == "unknown"


def test_spec_status_brand_rules() -> None:
    assert spec_status("Cisco Systems Or Equivalent", "Cisco Aironet") == "stated_compatible"
    assert spec_status("Ubiquiti Or Equivalent", "Cisco Aironet") == "equivalence_unverified"
    assert spec_status("Other / Meraki Mr36", "Cisco Aironet") == "brand_required_mismatch"
    assert spec_status("", "Cisco Aironet") == "spec_unspecified"


def test_unknown_condition_cannot_be_verified() -> None:
    reason, pair = evaluate_pair(inv(), dem())
    assert reason is None
    assert pair["tier"] == TIER_CANDIDATE
    assert "condition_unverified" in pair["flags"]
    assert pair["fill_quantity"] == "100"


def test_stated_condition_and_brand_is_verified_current() -> None:
    reason, pair = evaluate_pair(inv(condition_class="working"), dem())
    assert reason is None
    assert pair["tier"] == TIER_VERIFIED


def test_historical_side_is_replay_only() -> None:
    _, past_demand = evaluate_pair(inv(), dem(demand_status="historical"))
    _, past_supply = evaluate_pair(inv(availability="historical"), dem())
    expired_supply = evaluate_pair(inv(item_date="2026-01-01"), dem())[1]
    assert {past_demand["tier"], past_supply["tier"], expired_supply["tier"]} == {TIER_REPLAY}


def test_rejections_carry_reasons() -> None:
    assert evaluate_pair(inv(description="Cisco VOIP Phones"), dem())[0] == "device_type_mismatch"
    assert evaluate_pair(inv(condition_class="poor"), dem())[0] == "supply_unusable"
    assert evaluate_pair(inv(), dem(state="WA"))[0] == "geo_distant"
    assert evaluate_pair(inv(), dem(manufacturer_text="Other / Meraki Mr36"))[0] == "spec_brand_required_mismatch"
    assert evaluate_pair(inv(quantity="0"), dem())[0] == "quantity_invalid"
    assert evaluate_pair(inv(description="Drying rack"), dem())[0] == "device_type_unclassified"


def test_partial_fill_and_inputs_unmutated() -> None:
    inventory = [inv(quantity="10")]
    demand = [dem(quantity="40"), dem(request_id="r2", item_description="Switches And Necessary Software")]
    snapshot = ([dict(r) for r in inventory], [dict(r) for r in demand])
    result = match_all(inventory, demand)
    assert len(result.pairs) == 1
    assert result.pairs[0]["fill_ratio"] == "0.2500"
    assert "partial_fill" in result.pairs[0]["flags"]
    assert result.rejections == {"device_type_mismatch": 1}
    assert snapshot == (inventory, demand)
