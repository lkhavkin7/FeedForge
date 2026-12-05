import pytest
from pydantic import ValidationError

from app.config import Settings


def prod(password):
    """Settings as the production server would load them."""
    return Settings(_env_file=None, behind_tls_proxy=True, admin_password=password)


def test_default_password_rejected_in_production():
    with pytest.raises(ValidationError):
        prod("ChangeMe123!")   # the default; also too short now, but the explicit check still matters


def test_short_password_rejected_in_production():
    with pytest.raises(ValidationError):
        prod("Sh0rt!pw")


def test_no_digit_rejected_in_production():
    with pytest.raises(ValidationError):
        prod("a-long-password-with-no-number!")


def test_no_symbol_rejected_in_production():
    with pytest.raises(ValidationError):
        prod("ALongPasswordWithNumbers1234")


def test_12_characters_rejected_in_production():
    with pytest.raises(ValidationError):
        prod("Abcdefghij1!")   # 12 chars, has digit and symbol


def test_13_characters_accepted_in_production():
    assert prod("Abcdefghijk1!").admin_password == "Abcdefghijk1!"   # 13 chars


def test_strong_password_accepted_in_production():
    assert prod("a-long-random-pass-9F3").admin_password == "a-long-random-pass-9F3"


def test_default_password_allowed_in_dev():
    s = Settings(_env_file=None, behind_tls_proxy=False, admin_password="ChangeMe123!")
    assert s.admin_password == "ChangeMe123!"