# Release verification

**Release is blocked.** Direct dependency versions are pinned, but the checkout has no resolved `uv.lock`. The Python 3.12 service, real SDK connections, emulator, shared Redis counter and container image still need execution. No live Firebase project, cloud IAM change or deployment was used.

## Offline results

- `make offline-check` passed 27 dependency-free tests with Python 3.9.6 and checked both shell scripts for syntax. This covers identifiers, filters, field projection, typed outputs, cursor integrity and expiry, rate limit isolation, tool registration, demo seed guards, host and proxy rules, upload handling, local bearer validation, claim checks, key selection, cache behavior and database target selection.
- The signing-key refresh tests use synthetic data. JWT signature verification is exercised by the separate Pytest suite with real locally generated keys.
- The installed Codex CLI parsed the server URL, bearer variable and timeouts. A live Codex session has yet to connect.
- An offline attempt using uv 0.13.13 from the local pip cache found no Python 3.12 interpreter. Offline dependency resolution also reported missing FastAPI metadata. No substitute lock was generated.
- `make verify-lock` correctly refused the checkout without a committed lock. Shell syntax and Compose configuration checks do not build or run the image.

## Connected verification

Use an authorized environment with uv, Node 22 or newer, Java 21 or newer and Docker. The first run needs package downloads. Run `make setup`, inspect the resulting `uv.lock` and check the selected versions and package sources. After reviewing and committing that lock together with any required pin corrections, run the following with port 8080 free.

```sh
make release-check
```

The release target checks the lock against Git and uv, synchronizes dependencies, runs Ruff, Mypy, Pytest and the 90% coverage gate, then starts an isolated demo emulator, tests Redis with two clients, builds the Docker image and probes its HTTP interfaces. It performs no deployment. Stop on any failed check and repeat the full target after fixes.

CI can generate a candidate lock artifact for review if missing. An uncommitted candidate cannot satisfy the final lock check. CI was not executed during offline development.

## Before live traffic

Use the [deployment checklist](deployment.md) and [staging IAM procedure](firebase.md#staging-iam-verification) with explicit authorization. Verify the reader's effective permissions, actual gateway and issuer, proxy trust, indexes, quotas, sensitive-data controls and rollback plan. Never perform write tests on production records.
