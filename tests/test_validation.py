import pytest
from fastapi import HTTPException
from vless_admin.validation import validate_client_input


@pytest.mark.parametrize("flow", ["", "xtls-rprx-vision", "xtls-rprx-vision-udp443"])
def test_good_input_passes(flow: str) -> None:
    validate_client_input("user@example.test", flow)


@pytest.mark.parametrize(
    "email",
    ["", "a b@x", 'a"b@x', "a\\b@x", "a{b}@x", "a%b@x", "a\nb@x", "x" * 129],
)
def test_bad_email_is_a_400(email: str) -> None:
    with pytest.raises(HTTPException) as excinfo:
        validate_client_input(email, "")
    assert excinfo.value.status_code == 400


@pytest.mark.parametrize(
    "flow", ["none", "xtls-rprx-vision ", "other", "xtls-rprx-origin"]
)
def test_bad_flow_is_a_400(flow: str) -> None:
    with pytest.raises(HTTPException) as excinfo:
        validate_client_input("user@example.test", flow)
    assert excinfo.value.status_code == 400
