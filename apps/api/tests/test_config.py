import pytest

from app.core.config import Settings


def test_dev_has_fallback_secret():
    assert Settings(environment="development", jwt_secret="").effective_jwt_secret()


@pytest.mark.parametrize("secret", ["", "short-secret"])
def test_production_refuses_missing_or_weak_secret(secret):
    with pytest.raises(RuntimeError):
        Settings(environment="production", jwt_secret=secret).effective_jwt_secret()


def test_production_accepts_strong_secret():
    s = "x" * 48
    assert Settings(environment="production", jwt_secret=s).effective_jwt_secret() == s
