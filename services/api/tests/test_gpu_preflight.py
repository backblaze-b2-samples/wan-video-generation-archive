"""Preflight gate decisions use measured peaks without loading the model stack."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from gpu_preflight import check_peaks


@pytest.mark.parametrize(
    ("off_peak", "on_peak", "limit", "expected"),
    [
        (31.22, 11.3, 24.0, (True, True)),
        (31.22, 24.01, 24.0, (False, True)),
        (40.0, 11.3, 24.0, (True, False)),
        (40.01, 24.01, 24.0, (False, False)),
        (39.99, 24.0, 24.0, (True, True)),
        (31.22, 11.3, 11.0, (False, True)),
    ],
)
def test_check_peaks(off_peak, on_peak, limit, expected):
    assert check_peaks(off_peak, on_peak, limit) == expected
