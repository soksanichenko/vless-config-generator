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


def test_cross_origin_post_is_refused() -> None:
    headers = {**ADMIN, "Origin": "https://evil.example", "Host": "site.example"}
    assert client.post("/admin/clients", headers=headers).status_code == 403


def test_same_origin_post_passes_the_gate() -> None:
    headers = {**ADMIN, "Origin": "https://site.example", "Host": "site.example"}
    # Past the gate it fails on the missing form body (422), not with 403.
    assert client.post("/admin/clients", headers=headers).status_code == 422


def test_empty_flow_is_accepted_by_the_form() -> None:
    """The "empty (no flow)" option posts `flow=`, which must not be a 422."""
    headers = {**ADMIN, "Origin": "https://site.example", "Host": "site.example"}
    response = client.post(
        "/admin/clients", headers=headers, data={"email": "bad email", "flow": ""}
    )
    # Reaches the validation (400 for the bad email), not the form parsing (422).
    assert response.status_code == 400
