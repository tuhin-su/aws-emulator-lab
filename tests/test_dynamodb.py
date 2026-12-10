from __future__ import annotations

import time
import uuid

from tests.conftest import EmulatorClient


def _wait_for_table_active(
    emulator: EmulatorClient, table_name: str, timeout: float = 10.0
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = emulator.dynamodb("DescribeTable", {"TableName": table_name})
        if resp.status_code == 200:
            status = resp.json()["Table"]["TableStatus"]
            if status == "ACTIVE":
                return
        time.sleep(0.1)
    raise TimeoutError(f"DynamoDB table {table_name} did not become ACTIVE within {timeout}s")


def test_create_put_get_delete_table(emulator: EmulatorClient) -> None:
    table_name = f"emulator-test-{uuid.uuid4().hex[:12]}"
    create_resp = emulator.dynamodb(
        "CreateTable",
        {
            "TableName": table_name,
            "AttributeDefinitions": [{"AttributeName": "pk", "AttributeType": "S"}],
            "KeySchema": [{"AttributeName": "pk", "KeyType": "HASH"}],
            "BillingMode": "PAY_PER_REQUEST",
        },
    )
    assert create_resp.status_code == 200, create_resp.text

    try:
        _wait_for_table_active(emulator, table_name)

        list_resp = emulator.dynamodb("ListTables", {})
        assert list_resp.status_code == 200, list_resp.text
        assert table_name in list_resp.json()["TableNames"]

        put_resp = emulator.dynamodb(
            "PutItem",
            {
                "TableName": table_name,
                "Item": {"pk": {"S": "item-1"}, "value": {"S": "hello"}},
            },
        )
        assert put_resp.status_code == 200, put_resp.text

        get_resp = emulator.dynamodb(
            "GetItem",
            {"TableName": table_name, "Key": {"pk": {"S": "item-1"}}},
        )
        assert get_resp.status_code == 200, get_resp.text
        assert get_resp.json()["Item"]["value"] == {"S": "hello"}
    finally:
        _wait_for_table_active(emulator, table_name)
        del_resp = emulator.dynamodb("DeleteTable", {"TableName": table_name})
        assert del_resp.status_code == 200, del_resp.text
