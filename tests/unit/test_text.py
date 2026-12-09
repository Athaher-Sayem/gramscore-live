from app.utils.text import is_hex_color, is_valid_year, slugify


def test_slugify_produces_a_url_safe_value():
    assert slugify("South Para FC 2026") == "south-para-fc-2026"
    assert slugify("  Rahim  Uddin ") == "rahim-uddin"


def test_slugify_returns_empty_for_non_latin_names():
    assert slugify("দক্ষিণ পাড়া") == ""


def test_hex_color_validation():
    assert is_hex_color("#0d6b3f") is True
    assert is_hex_color("#FFF") is False
    assert is_hex_color("green") is False
    assert is_hex_color(None) is False


def test_founded_year_validation():
    assert is_valid_year(None) is True
    assert is_valid_year(2020) is True
    assert is_valid_year(1700) is False
    assert is_valid_year(2200) is False
