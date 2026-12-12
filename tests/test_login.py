import hashlib
from types import SimpleNamespace
from uuid import UUID

import pytest
from vless_admin import auth, sessions

CLIENT_UUID = UUID("12345678-1234-5678-1234-567812345678")


@pytest.fixture
def one_client(monkeypatch: pytest.MonkeyPatch) -> None:
    candidate = SimpleNamespace(client_uuid=CLIENT_UUID, status="dispatched")

    async def fake(_email: str) -> list[SimpleNamespace]:
        return [candidate]

    monkeypatch.setattr(auth, "client_list_by_email", fake)


async def test_right_uuid_logs_in(one_client: None) -> None:
    assert await auth.verify_client_login("a@b.c", str(CLIENT_UUID)) is not None


@pytest.mark.parametrize("bad", ["", "é", "12345678-1234-5678-1234-56781234567é"])
async def test_wrong_or_non_ascii_uuid_is_a_plain_refusal(
    one_client: None, bad: str
) -> None:
    assert await auth.verify_client_login("a@b.c", bad) is None


def test_session_cookie_is_signed_with_sha256() -> None:
    sessions.init_sessions("s" * 48)
    signer = sessions._serializer.make_signer(sessions._serializer.salt)
    assert signer.digest_method is hashlib.sha256


def test_site_session_lasts_seven_days() -> None:
    assert sessions.SITE_SESSION_TTL.days == 7
