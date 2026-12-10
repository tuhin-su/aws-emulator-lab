from __future__ import annotations

import xml.etree.ElementTree as ET

from tests.conftest import EmulatorClient, xml_find_text


def test_get_caller_identity(emulator: EmulatorClient) -> None:
    resp = emulator.query_api("sts", "2011-06-15", "GetCallerIdentity")
    assert resp.status_code == 200, resp.text

    root = ET.fromstring(resp.text)
    assert xml_find_text(root, "Account") == "000000000000"
    assert xml_find_text(root, "Arn") == "arn:aws:iam::000000000000:user/emulator"
    assert xml_find_text(root, "UserId")
    assert xml_find_text(root, "RequestId")
