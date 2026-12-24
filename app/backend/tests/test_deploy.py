"""What the files in `deploy/` have to agree on with the backend."""

import re
from pathlib import Path

from cepi_api.mcp_server import PATHS

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"


def test_caddy_passes_on_every_path_of_the_backend() -> None:
    [line] = re.findall(r"@backend path (.+)", (DEPLOY / "Caddyfile").read_text())
    expected = {re.sub(r"\{.*\}", "*", path) for path in PATHS} | {"/api/*"}
    assert set(line.split()) == expected


def test_the_backend_trusts_exactly_the_address_that_caddy_has() -> None:
    compose = (DEPLOY / "compose.yaml").read_text()
    [trusted] = re.findall(r"FORWARDED_ALLOW_IPS: (\S+)", compose)
    [caddy] = re.findall(r"ipv4_address: (\S+)", compose)
    assert trusted == caddy
