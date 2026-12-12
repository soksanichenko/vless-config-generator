"""Test setup: `app.py` loads its YAML config at import time."""

import os
import tempfile
from pathlib import Path

_config = Path(tempfile.mkdtemp()) / "config.yaml"
_config.write_text('session_secret_key: "' + "s" * 48 + '"\n')
os.environ["CONFIG_PATH"] = str(_config)
