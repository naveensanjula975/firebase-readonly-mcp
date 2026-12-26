# Verification status

This checkout was built with an offline execution constraint. The machine had Apple Python 3.9.6, Node 24, Java 25, Docker CLI and Codex CLI. Python 3.12, uv, the Firebase CLI and emulator jar, the project packages and an active Docker daemon were unavailable. No live Firebase project, IAM change, deployment or paid resource was used.

## Completed locally

- Eleven dependency-free tests passed via `python3 -B -m unittest tests.unit.test_boundaries tests.security.test_static -v`. They exercise safe identifiers, output filtering, dates, valid and invalid filters, cursor tampering, binding and expiry, independent rate limits, emulator target refusal and static checks of the repository and seven tool registrations.
- All project Python sources compiled to bytecode with the available interpreter. This checks syntax only. Application imports and third-party API compatibility require the project environment.
- TOML, JSON and YAML files parsed. The example environment has all 33 settings. The setup helper generated a private file in an isolated directory and preserved it on repeat execution. Docker Compose accepted both profiles with environment resolution disabled. All Makefile targets were dry-run.
- In a temporary Codex home, the installed CLI listed the server and parsed its Streamable HTTP URL, bearer variable and both timeouts. No model or client session connected to a running server.

## Outstanding release checks

Direct package versions are pinned in `pyproject.toml`. A tested transitive dependency lock could not be generated offline. The Makefile and CI resolve it only when absent. The Dockerfile and subsequent dependency syncs require a matching lock.

On a connected development machine, run the following in order from the checkout.

```sh
make setup
uv lock --check
make check
make test-mcp
npx --yes firebase-tools@15.4.0 emulators:exec --only firestore --project demo-firebase-mcp "make test-integration"
make docker-build
```

Review and commit `uv.lock` after successful resolution and checks. Confirm the 90% coverage threshold, Ruff and Mypy results, run the [manual REST and Codex smoke checks](../README.md), and exercise the Redis profile before relying on it. CI has been defined but has not run here.

Verify cloud identity, effective IAM permissions, gateway header handling, OAuth token issuer behavior, indexes and quotas separately in an explicitly authorized staging environment. No production readiness is asserted.
