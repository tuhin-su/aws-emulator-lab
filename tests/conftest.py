from __future__ import annotations

import configparser
import datetime
import hashlib
import hmac
import os
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pytest
import requests


def _canonical_query(params: dict[str, str] | None) -> str:
    if not params:
        return ""
    encoded = [
        (
            urllib.parse.quote(str(k), safe="-_.~"),
            urllib.parse.quote(str(v), safe="-_.~"),
        )
        for k, v in params.items()
    ]
    encoded.sort()
    return "&".join(f"{k}={v}" for k, v in encoded)


@dataclass(frozen=True)
class EmulatorConfig:
    port: int
    base_dir: Path
    endpoint_url: str
    ca_bundle: Path
    credentials_file: Path
    config_file: Path
    access_key_id: str
    secret_access_key: str
    region: str


def load_emulator_config() -> EmulatorConfig:
    port = int(os.environ.get("EMULATOR_PORT", "9297"))
    base_dir = Path(os.environ.get("HOME", str(Path.home()))) / ".aws" / "emulator" / str(port)
    endpoint_url = os.environ.get("AWS_ENDPOINT_URL", f"https://127.0.0.1:{port}").rstrip("/")
    ca_bundle = Path(os.environ.get("AWS_CA_BUNDLE", str(base_dir / "ca.pem")))
    credentials_file = Path(
        os.environ.get("AWS_SHARED_CREDENTIALS_FILE", str(base_dir / "emulator_credentials"))
    )
    config_file = Path(os.environ.get("AWS_CONFIG_FILE", str(base_dir / "config")))
    region = os.environ.get("AWS_REGION", "us-east-1")

    if not ca_bundle.is_file() or not credentials_file.is_file():
        pytest.fail(
            f"Emulator runtime files not found under {base_dir}. "
            "Start the emulator first with `make up`."
        )

    parser = configparser.ConfigParser()
    parser.read(credentials_file)
    access_key_id = parser["default"]["aws_access_key_id"]
    secret_access_key = parser["default"]["aws_secret_access_key"]

    return EmulatorConfig(
        port=port,
        base_dir=base_dir,
        endpoint_url=endpoint_url,
        ca_bundle=ca_bundle,
        credentials_file=credentials_file,
        config_file=config_file,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region=region,
    )


class EmulatorClient:
    """Minimal SigV4-capable HTTP client for testing the local AWS Emulator."""

    def __init__(self, config: EmulatorConfig) -> None:
        self.config = config
        self._parsed = urllib.parse.urlparse(config.endpoint_url)
        self.session = requests.Session()
        self.session.verify = str(config.ca_bundle)

    def _sign_headers(
        self,
        method: str,
        service: str,
        path: str,
        canonical_query: str,
        headers: dict[str, str] | None,
        body: bytes,
    ) -> dict[str, str]:
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")

        hdrs: dict[str, str] = {
            "host": self._parsed.netloc,
            "x-amz-date": amz_date,
        }
        if headers:
            hdrs.update({k.lower(): v for k, v in headers.items()})

        payload_hash = hashlib.sha256(body).hexdigest()
        hdrs["x-amz-content-sha256"] = payload_hash

        signed_keys = sorted(hdrs.keys())
        canonical_headers = "".join(f"{k}:{hdrs[k].strip()}\n" for k in signed_keys)
        signed_headers = ";".join(signed_keys)

        canonical_request = (
            f"{method}\n{path}\n{canonical_query}\n"
            f"{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )
        scope = f"{date_stamp}/{self.config.region}/{service}/aws4_request"
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n"
            f"{hashlib.sha256(canonical_request.encode()).hexdigest()}"
        )

        def _hmac(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode(), hashlib.sha256).digest()

        k_date = _hmac(("AWS4" + self.config.secret_access_key).encode(), date_stamp)
        k_region = _hmac(k_date, self.config.region)
        k_service = _hmac(k_region, service)
        k_signing = _hmac(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode(), hashlib.sha256).hexdigest()

        hdrs["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.config.access_key_id}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return hdrs

    def request(
        self,
        method: str,
        service: str,
        path: str = "/",
        query_params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> requests.Response:
        canonical_query = _canonical_query(query_params)
        signed = self._sign_headers(method, service, path, canonical_query, headers, body)
        url = f"{self.config.endpoint_url}{path}"
        if canonical_query:
            url = f"{url}?{canonical_query}"
        return self.session.request(method, url, headers=signed, data=body, timeout=10)

    def health(self) -> requests.Response:
        return self.session.get(f"{self.config.endpoint_url}/__admin/health", timeout=10)

    def query_api(
        self,
        service: str,
        version: str,
        action: str,
        params: dict[str, str] | None = None,
        path: str = "/",
    ) -> requests.Response:
        form = {"Action": action, "Version": version}
        if params:
            form.update(params)
        body = urllib.parse.urlencode(form).encode()
        return self.request(
            "POST",
            service,
            path=path,
            headers={"content-type": "application/x-www-form-urlencoded"},
            body=body,
        )

    def dynamodb(self, operation: str, payload: dict) -> requests.Response:
        import json

        body = json.dumps(payload).encode()
        return self.request(
            "POST",
            "dynamodb",
            headers={
                "content-type": "application/x-amz-json-1.0",
                "x-amz-target": f"DynamoDB_20120810.{operation}",
            },
            body=body,
        )


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1]


def xml_find_text(root: ET.Element, name: str) -> str | None:
    for elem in root.iter():
        if strip_ns(elem.tag) == name:
            return elem.text
    return None


@pytest.fixture(scope="session")
def emulator_config() -> EmulatorConfig:
    return load_emulator_config()


@pytest.fixture(scope="session")
def emulator(emulator_config: EmulatorConfig) -> EmulatorClient:
    client = EmulatorClient(emulator_config)
    resp = client.health()
    assert resp.status_code == 200 and resp.text.strip() == "ok"
    return client


@pytest.fixture()
def s3_bucket(emulator: EmulatorClient) -> Iterator[str]:
    bucket = f"aws-emulator-test-{uuid.uuid4().hex[:12]}"
    resp = emulator.request("PUT", "s3", path=f"/{bucket}")
    assert resp.status_code in (200, 201), f"Failed creating bucket {bucket}: {resp.text}"
    try:
        yield bucket
    finally:
        # Clean up any objects left in the bucket before deleting the bucket itself.
        list_resp = emulator.request(
            "GET", "s3", path=f"/{bucket}", query_params={"list-type": "2"}
        )
        if list_resp.status_code == 200:
            root = ET.fromstring(list_resp.text)
            for elem in root.iter():
                if strip_ns(elem.tag) == "Key" and elem.text:
                    emulator.request("DELETE", "s3", path=f"/{bucket}/{elem.text}")
        emulator.request("DELETE", "s3", path=f"/{bucket}")
