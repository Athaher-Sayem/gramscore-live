import pytest
from app.services.standings import _overs_value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"overs": "12.4", "balls_per_over": 6}, 12 + 4 / 6),
        ({"overs": "10.0", "balls_per_over": 6}, 10.0),
        ({"overs": "4.2", "balls_per_over": 8}, 4 + 2 / 8),
        ({"overs": 20.0}, 20.0),
        (None, None),
        ("not-a-number", None),
    ],
)
def test_overs_value_converts_overs_to_decimal(value, expected):
    assert _overs_value(value) == expected
