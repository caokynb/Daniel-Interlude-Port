import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import dan_scale


EXPECTED_GREEK = [
    "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta",
    "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi",
    "Rho", "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi", "Omega",
]


def test_order_contains_full_greek_alphabet():
    assert dan_scale.ORDER[:7] == ["4th", "5th", "6th", "7th", "8th", "9th", "10th"]
    assert dan_scale.ORDER[7:] == EXPECTED_GREEK
    assert len(dan_scale.ORDER) == 31


def test_extended_greek_tiers_boundaries_and_labels():
    # Means are strictly increasing across all tiers
    means = [dan_scale.DAN_MEANS[d] for d in dan_scale.ORDER]
    assert all(a < b for a, b in zip(means, means[1:]))

    # Below 4th and above Omega remain bounded
    assert dan_scale.get_dan_from_diff(0.0) == ("<4th Low", "N/A")
    assert dan_scale.get_dan_from_diff(dan_scale.DAN_MEANS["Omega"] + 1.0) == ("? ? ? ? ?", "N/A")

    # Kappa upper edge (19.90) transitions cleanly into Lambda Low
    assert dan_scale.get_dan_from_diff(19.60) == ("Kappa Mid", 20.5)
    assert dan_scale.get_dan_from_diff(19.95) == ("Lambda Low", 21.08)

    # Omega maps to tier 34 (4th=4 .. Omega=34)
    label, numeric = dan_scale.get_dan_from_diff(dan_scale.DAN_MEANS["Omega"])
    assert label == "Omega Mid"
    assert numeric == 34.5
