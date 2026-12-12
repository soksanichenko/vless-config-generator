import pytest
from starlette.testclient import TestClient
from vless_admin.app import app

# No lifespan (no `with`): the gate answers before any database or Redis use.
client = TestClient(app, follow_redirects=False)

ADMIN = {"X-Discord-Access-Level": "admin"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/admin/"),
        ("GET", "/admin/clients/status"),
        ("POST", "/admin/clients"),
        ("POST", "/admin/clients/00000000-0000-0000-0000-000000000000/delete"),
        ("GET", "/admin"),
        ("GET", "/administrator"),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"X-Discord-Access-Level": "member"}, {"X-Discord-Access-Level": ""}],
)
def test_admin_routes_need_the_admin_grant(
    method: str, path: str, headers: dict[str, str]
) -> None:
    assert client.request(method, path, headers=headers).status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/admin/login"), ("POST", "/admin/login"), ("POST", "/admin/logout")],
)
def test_the_password_login_is_gone(method: str, path: str) -> None:
    assert client.request(method, path, headers=ADMIN).status_code in (404, 405)


def test_admin_auth_endpoint_is_gone() -> None:
    assert client.get("/admin/auth", headers=ADMIN).status_code == 404
