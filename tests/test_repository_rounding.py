"""Profiles are rounded to PROFILE_DECIMALS in every repository (decision, Phase 2 Task 7).

Postgres and DuckDB sum floats in a different order, so an average can differ in its last binary digit
(~1e-16 relative); on a half cent that flipped a rounded money value in ~10% of engine outputs. Rounding
the profile's floats to 6 decimals before the engine sees them makes both backends feed it the same numbers.
"""
import json
import math

from tangerine.repository import PROFILE_DECIMALS, round_profile


def test_floats_are_rounded_to_six_decimals():
    assert PROFILE_DECIMALS == 6
    got = round_profile({"buffer": 17611.86333333333, "b2": 17611.863333333335, "cv": 1.1517439373076415})
    assert got == {"buffer": 17611.863333, "b2": 17611.863333, "cv": 1.151744}


def test_the_two_backends_last_bit_noise_disappears():
    """Real pairs from the contract test: different doubles in, the same double out."""
    pairs = [(17611.86333333333, 17611.863333333335), (10634.055000000002, 10634.055),
             (0.00502389129361608, 0.005023891293616082), (2.0479851497055193, 2.0479851497055197)]
    for duck, pg in pairs:
        assert duck != pg
        assert round_profile({"x": duck}) == round_profile({"x": pg})


def test_other_values_are_untouched():
    profile = {"account_id": 20111, "months_of_history": 72, "is_pensioner": True, "has_card": False,
               "owner_gender": "M", "loan_status": None, "first_month": "2020-01"}
    assert round_profile(profile) == profile
    assert [type(v) for v in round_profile(profile).values()] == [type(v) for v in profile.values()]


def test_no_negative_zero():
    """-1e-9 and +1e-9 must serialise alike ("0.0"), not as "-0.0" and "0.0"."""
    got = round_profile({"a": -1e-9, "b": 1e-9})
    assert json.dumps(got) == '{"a": 0.0, "b": 0.0}'
    assert math.copysign(1, got["a"]) == 1


def test_key_order_is_kept():
    assert list(round_profile({"z": 1.0, "a": 2.0, "m": 3})) == ["z", "a", "m"]
