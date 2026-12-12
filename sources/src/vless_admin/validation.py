"""Validation of the admin form inputs that become workflow inputs.

Mirrors what infra's `add_vless_client.yml` accepts, so a bad value is a
400 here instead of a failed workflow run (the playbook stays the authority).
"""

import re

from fastapi import HTTPException

# No whitespace, quotes, backslash, braces or `%`: the value ends up in a
# templated xray config and in Ansible extra-vars.
_EMAIL_RE = re.compile(r'^[^\s"\\{}%]{1,128}$')
ALLOWED_FLOWS = frozenset({"", "xtls-rprx-vision", "xtls-rprx-vision-udp443"})


def validate_client_input(email: str, flow: str) -> None:
    """Raise a 400 unless `email` and `flow` are acceptable workflow inputs."""
    if not _EMAIL_RE.fullmatch(email):
        raise HTTPException(status_code=400, detail="Invalid email")
    if flow not in ALLOWED_FLOWS:
        raise HTTPException(status_code=400, detail="Invalid flow")
