from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET

from tests.conftest import EmulatorClient, xml_find_text


def test_create_send_receive_delete_queue(emulator: EmulatorClient) -> None:
    queue_name = f"emulator-test-{uuid.uuid4().hex[:12]}"
    create_resp = emulator.query_api(
        "sqs", "2012-11-05", "CreateQueue", {"QueueName": queue_name}
    )
    assert create_resp.status_code == 200, create_resp.text
    queue_url = xml_find_text(ET.fromstring(create_resp.text), "QueueUrl")
    assert queue_url

    try:
        send_resp = emulator.query_api(
            "sqs",
            "2012-11-05",
            "SendMessage",
            {"QueueUrl": queue_url, "MessageBody": "hello-sqs"},
        )
        assert send_resp.status_code == 200, send_resp.text

        recv_resp = emulator.query_api(
            "sqs",
            "2012-11-05",
            "ReceiveMessage",
            {"QueueUrl": queue_url, "MaxNumberOfMessages": "1"},
        )
        assert recv_resp.status_code == 200, recv_resp.text
        recv_root = ET.fromstring(recv_resp.text)
        assert xml_find_text(recv_root, "Body") == "hello-sqs"
        receipt = xml_find_text(recv_root, "ReceiptHandle")
        assert receipt

        del_msg_resp = emulator.query_api(
            "sqs",
            "2012-11-05",
            "DeleteMessage",
            {"QueueUrl": queue_url, "ReceiptHandle": receipt},
        )
        assert del_msg_resp.status_code == 200, del_msg_resp.text
    finally:
        del_q_resp = emulator.query_api(
            "sqs", "2012-11-05", "DeleteQueue", {"QueueUrl": queue_url}
        )
        assert del_q_resp.status_code == 200, del_q_resp.text
