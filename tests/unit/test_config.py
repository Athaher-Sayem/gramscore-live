from app.config import validate_production_config
from app.utils.http import is_safe_next


def test_safe_next_accepts_local_paths():
    assert is_safe_next("/") is True
    assert is_safe_next("/matches/south-para-vs-north-para") is True
    assert is_safe_next("/tournaments?page=2") is True


def test_safe_next_rejects_external_and_protocol_relative_urls():
    assert is_safe_next("https://evil.example") is False
    assert is_safe_next("//evil.example/path") is False
    assert is_safe_next("\\\\evil.example") is False
    assert is_safe_next("javascript:alert(1)") is False
    assert is_safe_next("") is False


def test_production_config_rejects_placeholder_secret():
    config = {"SECRET_KEY": "replace-this-with-a-long-random-value"}
    try:
        validate_production_config(config)
    except RuntimeError as error:
        assert "SECRET_KEY" in str(error)
    else:
        raise AssertionError("placeholder secret was accepted")


def test_production_config_accepts_a_real_secret():
    config = {"SECRET_KEY": "a-long-random-production-secret-value"}
    validate_production_config(config)
