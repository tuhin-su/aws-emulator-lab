# AWS Emulator Lab

Containerized local [AWS Emulator](https://downloads.aws.com/aws-emulator/packages/aws-emulator/LTS/latest/aws-emulator-x86_64.rpm) setup using rootless Podman, complete with HTTPS/SigV4 configuration and a `pytest` integration test suite.

## Prerequisites

- **Podman** (rootless mode supported via `--userns=keep-id`)
- **GNU Make**
- **Python 3** with `pytest` and `requests` (for running the test suite)
- **curl** (optional, for quick health checks)
- **AWS CLI / SDK** (optional, for interacting with the emulator from your own tools)

## Quick Start

1. **Build the container image:**

   ```bash
   make build
   ```

2. **Start the emulator:**

   ```bash
   make up
   ```

   This starts the `aws-emulator-lab` container in the background on `https://127.0.0.1:9297` and mounts `~/.aws/emulator` into the container so the generated TLS certificates and credentials are available on the host.

3. **Verify the health endpoint:**

   ```bash
   curl --cacert ~/.aws/emulator/9297/ca.pem https://127.0.0.1:9297/__admin/health
   # Expected output: ok
   ```

4. **Run the test suite:**

   ```bash
   make test
   ```

5. **Stop and remove the container when done:**

   ```bash
   make down
   ```

## Make Targets

| Target | Description |
| --- | --- |
| `make build` | Build the `aws-emulator-lab` Podman image from `Dockerfile`. |
| `make up` | Create `~/.aws/emulator` and start the detached `aws-emulator-lab` container on port `9297` (override with `PORT=<port>`). |
| `make down` | Stop and remove the `aws-emulator-lab` container. |
| `make logs` | Follow container logs (`podman logs -f aws-emulator-lab`). |
| `make test` | Run the `pytest -v` integration suite in `tests/`. |
| `make clean` | Stop/remove the container and remove the `aws-emulator-lab` image. |
| `make publish` | Create and push a public GitHub repository via `gh repo create`. |

## Runtime Files & Environment

When the emulator starts on port `9297`, it generates per-instance configuration under `~/.aws/emulator/9297/`:

- `ca.pem` — Self-signed CA certificate for HTTPS verification
- `config` — AWS CLI/SDK profile configuration (`region`, `endpoint_url`, `ca_bundle`, `s3.signature_version = s3v4`)
- `emulator_credentials` — Ephemeral SigV4 `aws_access_key_id` and `aws_secret_access_key`
- `truststore.p12` — PKCS#12 truststore for Java clients

### Container Defaults (`Dockerfile` & `Makefile`)

- **Bind address:** `EMULATOR_BIND_ADDRESS=0.0.0.0` inside the container, published only to `127.0.0.1:9297` on the host
- **Telemetry:** `EMULATOR_TELEMETRY=off`
- **Memory limit:** `2g` (`--memory=2g --memory-swap=2g`)
- **User namespace:** `--userns=keep-id` so the container UID `1000` has write access to `~/.aws/emulator`

## Using with AWS CLI or SDKs

Point your client at the emulator's generated files and endpoint:

```bash
export AWS_ENDPOINT_URL="https://127.0.0.1:9297"
export AWS_CA_BUNDLE="$HOME/.aws/emulator/9297/ca.pem"
export AWS_SHARED_CREDENTIALS_FILE="$HOME/.aws/emulator/9297/emulator_credentials"
export AWS_CONFIG_FILE="$HOME/.aws/emulator/9297/config"
export AWS_EC2_METADATA_DISABLED=true
export AWS_REGION="us-east-1"
```

Example with the AWS CLI:

```bash
aws sts get-caller-identity
aws s3 mb s3://my-local-bucket
aws s3 ls
```

> **Note:** Clear any real `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, or `AWS_PROFILE` variables in your shell so requests sign with `emulator_credentials` instead of real AWS credentials.

## Test Suite

The tests in `tests/` use `requests` and a lightweight built-in SigV4 signer (`tests/conftest.py`), so neither `aws` CLI nor `boto3` is required:

- `tests/test_health.py` — Health endpoint (`/__admin/health`), runtime file checks, and rejection (`403`) of unsigned requests
- `tests/test_sts.py` — `STS GetCallerIdentity` (account `000000000000`)
- `tests/test_s3.py` — S3 bucket creation/listing, object `PUT`/`GET`/`DELETE`, and `ListObjectsV2` prefix filtering
- `tests/test_dynamodb.py` — DynamoDB `CreateTable`, `DescribeTable` (`ACTIVE` polling), `ListTables`, `PutItem`, `GetItem`, and `DeleteTable`
- `tests/test_sqs.py` — SQS `CreateQueue`, `SendMessage`, `ReceiveMessage`, `DeleteMessage`, and `DeleteQueue`

If you run the emulator on a custom port, pass `EMULATOR_PORT`:

```bash
make up PORT=9300
EMULATOR_PORT=9300 make test
```

## Project Structure

```text
.
├── Dockerfile              # Amazon Linux 2023 image with aws-emulator RPM
├── Makefile                # Container lifecycle and test commands
├── README.md               # Project guide
├── docs/                   # Documentation directory
└── tests/                  # Pytest integration test suite
    ├── __init__.py
    ├── conftest.py         # SigV4 client and fixtures
    ├── test_dynamodb.py
    ├── test_health.py
    ├── test_s3.py
    ├── test_sqs.py
    └── test_sts.py
```

## Troubleshooting

- **Container fails with `Permission denied (os error 13)`:** Ensure `--userns=keep-id` is present in `podman run` (configured in `Makefile`) and `~/.aws/emulator` is owned by your user.
- **`container name "aws-emulator-lab" is already in use`:** Run `make down` before `make up`.
- **Tests fail with `Emulator runtime files not found`:** Confirm the container is running (`podman ps` / `make logs`) before running `make test`.
