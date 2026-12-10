from __future__ import annotations

import xml.etree.ElementTree as ET

from tests.conftest import EmulatorClient, strip_ns


def test_create_and_list_bucket(emulator: EmulatorClient, s3_bucket: str) -> None:
    resp = emulator.request("GET", "s3", path="/")
    assert resp.status_code == 200, resp.text

    root = ET.fromstring(resp.text)
    buckets = [
        elem.text
        for elem in root.iter()
        if strip_ns(elem.tag) == "Name" and elem.text
    ]
    assert s3_bucket in buckets


def test_put_get_delete_object(emulator: EmulatorClient, s3_bucket: str) -> None:
    key = "hello/world.txt"
    payload = b"hello from aws emulator test\n"

    put_resp = emulator.request(
        "PUT",
        "s3",
        path=f"/{s3_bucket}/{key}",
        headers={"content-type": "text/plain"},
        body=payload,
    )
    assert put_resp.status_code in (200, 201), put_resp.text

    get_resp = emulator.request("GET", "s3", path=f"/{s3_bucket}/{key}")
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.content == payload

    del_resp = emulator.request("DELETE", "s3", path=f"/{s3_bucket}/{key}")
    assert del_resp.status_code in (200, 204), del_resp.text

    missing_resp = emulator.request("GET", "s3", path=f"/{s3_bucket}/{key}")
    assert missing_resp.status_code == 404


def test_list_objects_v2_with_prefix(emulator: EmulatorClient, s3_bucket: str) -> None:
    for key in ("dir/a.txt", "dir/b.txt", "other.txt"):
        resp = emulator.request("PUT", "s3", path=f"/{s3_bucket}/{key}", body=b"data")
        assert resp.status_code in (200, 201), resp.text

    list_resp = emulator.request(
        "GET",
        "s3",
        path=f"/{s3_bucket}",
        query_params={"list-type": "2", "prefix": "dir/"},
    )
    assert list_resp.status_code == 200, list_resp.text

    root = ET.fromstring(list_resp.text)
    keys = [
        elem.text
        for elem in root.iter()
        if strip_ns(elem.tag) == "Key" and elem.text
    ]
    assert sorted(keys) == ["dir/a.txt", "dir/b.txt"]
