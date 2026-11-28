import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import dan_scale


EXPECTED_GREEK = [
    "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta",
    "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi",
    "Rho", "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi", "Omega",
]

EXPECTED_HEBREW = [
    "Aleph", "Bet", "Gimel", "Dalet", "He", "Vav", "Zayin", "Chet",
    "Tet", "Yod", "Kaf", "Lamed", "Mem", "Nun", "Samekh", "Ayin",
    "Pe", "Tsadi", "Qof", "Resh", "Shin", "Tav",
]


def test_order_contains_full_greek_and_hebrew_alphabets():
    assert dan_scale.ORDER[:7] == ["4th", "5th", "6th", "7th", "8th", "9th", "10th"]
    assert dan_scale.ORDER[7:31] == EXPECTED_GREEK
    assert dan_scale.ORDER[31:] == EXPECTED_HEBREW
    assert len(dan_scale.ORDER) == 53


def test_extended_greek_and_hebrew_tiers_boundaries_and_labels():
    # Means are strictly increasing across all tiers
    means = [dan_scale.DAN_MEANS[d] for d in dan_scale.ORDER]
    assert all(a < b for a, b in zip(means, means[1:]))

    # Below 4th and above Tav remain bounded
    assert dan_scale.get_dan_from_diff(0.0) == ("<4th Low", "N/A")
    assert dan_scale.get_dan_from_diff(dan_scale.DAN_MEANS["Tav"] + 1.0) == ("? ? ? ? ?", "N/A")

    # Kappa -> Lambda and Omega -> Aleph transitions
    assert dan_scale.get_dan_from_diff(19.60) == ("Kappa Mid", 20.5)
    assert dan_scale.get_dan_from_diff(19.95) == ("Lambda Low", 21.08)
    assert dan_scale.get_dan_from_diff(28.00) == ("Omega Mid", 34.5)
    assert dan_scale.get_dan_from_diff(28.35) == ("Aleph Low", 35.08)

    # Tav maps to tier 56 (4th=4 .. Omega=34, Aleph=35 .. Tav=56)
    label, numeric = dan_scale.get_dan_from_diff(dan_scale.DAN_MEANS["Tav"])
    assert label == "Tav Mid"
    assert numeric == 56.5
