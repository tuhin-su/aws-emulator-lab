from __future__ import annotations

import requests

from tests.conftest import EmulatorClient, EmulatorConfig


def test_health_endpoint_returns_ok(emulator: EmulatorClient) -> None:
    resp = emulator.health()
    assert resp.status_code == 200
    assert resp.text.strip() == "ok"


def test_emulator_runtime_files_exist(emulator_config: EmulatorConfig) -> None:
    assert emulator_config.ca_bundle.is_file()
    assert emulator_config.credentials_file.is_file()
    assert emulator_config.config_file.is_file()
    assert emulator_config.access_key_id.startswith("EMULATOR")
    assert len(emulator_config.secret_access_key) > 0


def test_unauthenticated_aws_request_is_rejected(emulator_config: EmulatorConfig) -> None:
    resp = requests.post(
        f"{emulator_config.endpoint_url}/",
        headers={"content-type": "application/x-www-form-urlencoded"},
        data=b"Action=GetCallerIdentity&Version=2011-06-15",
        verify=str(emulator_config.ca_bundle),
        timeout=10,
    )
    assert resp.status_code == 403
