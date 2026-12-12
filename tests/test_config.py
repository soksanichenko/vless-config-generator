import pytest
from pydantic import ValidationError
from vless_admin.config import AppConfig


def test_accepts_a_long_session_secret() -> None:
    assert AppConfig(session_secret_key="x" * 32).session_secret_key == "x" * 32


@pytest.mark.parametrize("bad", ["", "short", "x" * 31])
def test_rejects_a_weak_session_secret(bad: str) -> None:
    with pytest.raises(ValidationError, match="session_secret_key"):
        AppConfig(session_secret_key=bad)


def test_defaults_alone_do_not_start() -> None:
    with pytest.raises(ValidationError):
        AppConfig()


def test_error_does_not_echo_the_secret() -> None:
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(session_secret_key="q" * 16)
    assert "q" * 16 not in str(excinfo.value)
