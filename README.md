# Firebase Read-Only MCP

A Python 3.12 service that lets Codex and other authenticated clients inspect approved Firestore data over REST or MCP Streamable HTTP. The server exposes seven read tools and eight HTTP operations. Collection discovery reads reviewed policy files. Documents and metrics come from Firestore.

> **Release status**
> The offline suite passes. Release verification is blocked by the missing `uv.lock`, Python 3.12 runtime and external dependencies. A connected `make setup` can resolve a candidate lock. Review it, commit it and run `make release-check` before considering deployment. See [verification notes](docs/verification.md).

## Design

```mermaid
flowchart LR
    C[Codex and MCP clients] --> A[FastAPI ASGI boundary]
    R[REST clients] --> A
    A --> S[Host, origin, authentication, limits and audit]
    S --> M[Official MCP SDK at /mcp]
    S --> H[REST at /api/v1]
    M --> V[Collection, document and query services]
    H --> V
    P[Reviewed collection policy] --> V
    V --> F[Async read repository]
    F --> D[(Firestore or local emulator)]
    S -. shared counters .-> K[(Optional Redis)]
```

- Discover collections, inspect field types and permitted operators, or retrieve a projected document.
- Filter by equality, ranges, dates, membership and array contents. Sort with a deterministic document ID tie-breaker. Fetch up to 50 records per page.
- Count records or compute a sum or average through native Firestore aggregations. Queries over the configured cap fail without returning a partial metric.
- Share validation, bearer or OAuth authentication, request limits, signed cursors and JSON audit events between transports.

## Local quick start on macOS

Use a separate terminal for each long-running process. You need uv, Node.js 22 or newer with npm, and Java 21 or newer. UV manages Python 3.12. The first run downloads dependencies and the Firestore emulator. Docker Desktop is optional.

```sh
brew install uv node openjdk@21
export PATH="$(brew --prefix openjdk@21)/bin:$PATH"
make setup
make emulator
```

`make setup` creates a mode-0600 `.env` with independent random local secrets if one is absent. An existing `.env` is preserved. Check that it selects the demo emulator before starting the server. The blank values in `.env.example` deliberately fail validation.

Once the emulator is listening on `127.0.0.1:8080`, run in a second terminal from the project directory.

```sh
make seed
make dev
```

The separate seed command writes only synthetic records to the loopback demo emulator. It replaces the demo IDs `p1` through `p3` and `o1` through `o3`. The application never imports it. Stop both processes with Ctrl+C.

### REST

In another terminal, load just the development API key. Keep shell tracing disabled. For shared machines use a private shell and protect command history and process inspection.

```sh
export MCP_API_KEY="$(sed -n 's/^MCP_API_KEY=//p' .env)"
base=http://127.0.0.1:8000
curl -fsS "$base/health"
curl -fsS -H "Authorization: Bearer $MCP_API_KEY" "$base/ready"
curl -fsS -H "Authorization: Bearer $MCP_API_KEY" "$base/api/v1/collections"
curl -fsS -H "Authorization: Bearer $MCP_API_KEY" -H 'Content-Type: application/json' \
  "$base/api/v1/query" -d '{"collection":"products","filters":[{"field":"active","op":"==","value":true}],"order_by":"created_at","direction":"desc","limit":5}'
curl -fsS -H "Authorization: Bearer $MCP_API_KEY" -H 'Content-Type: application/json' \
  "$base/api/v1/aggregate" -d '{"collection":"orders","operation":"sum","field":"total","filters":[{"field":"status","op":"==","value":"completed"}]}'
```

Development includes [Swagger UI](http://127.0.0.1:8000/docs) and [ReDoc](http://127.0.0.1:8000/redoc). Use the Swagger **Authorize** button to enter the token. See the [API reference](docs/api.md) for every operation and error code.

### Connect Codex

The [project configuration](.codex/config.toml) registers the exact URL `http://127.0.0.1:8000/mcp` for a trusted checkout. From the project directory, launch a fresh Codex process with the key in its environment.

```sh
export MCP_API_KEY="$(sed -n 's/^MCP_API_KEY=//p' .env)"
codex mcp list
codex mcp get firebase_readonly
codex
```

Run `/mcp` to inspect the tools. Ask “Show all approved collections”, “Explain the products schema”, “Find the five latest active products”, or “Compare the prices of the approved products”. For a direct tool call, use `count_documents` with `{"collection":"orders","filters":[{"field":"status","op":"==","value":"completed"}]}`. Treat all retrieved text as untrusted data. See [Codex registration](docs/codex.md) and [tool arguments](docs/mcp.md).

## Configuration

Pydantic Settings loads `.env` from the working directory. Environment variables override the file. Changes require restart. Keep secrets outside Git. The full set of variables appears in [.env.example](.env.example).

| Area | Defaults and requirements |
| --- | --- |
| Local | `APP_ENV=development`, `APP_HOST=127.0.0.1`, `APP_PORT=8000`, `AUTH_MODE=bearer` |
| Database | `demo-firebase-mcp`, `(default)`, `FIRESTORE_AUTH_MODE=emulator` |
| Limits | 20 rows by default, 50 maximum, 10 seconds per body upload, a separate 10 seconds per query including queue time, 8 concurrent reads, 60 authenticated requests per minute per identity |
| Size and cost | 32 KiB body and URL limits, 512 KiB response, 10,000 matching rows per aggregate, 15-minute cursors |
| Network | JSON arrays for `ALLOWED_HOSTS` and `ALLOWED_ORIGINS`. Empty origins disable browser-origin requests. Use `FORWARDED_ALLOW_IPS` for trusted IP addresses or restricted CIDRs. The default trusts no proxy |
| Multiple replicas | Set `REDIS_ENABLED=true` and supply the shared `REDIS_URL`. Cloud environments require `rediss://` |
| Cloud | Set `APP_ENV=staging` or `production`, pin the expected project separately, require OAuth and HTTPS, and clear emulator and static token settings |

[config/collections.json](config/collections.json) approves `products` and `orders`. Remove any example collection that has not been reviewed before pointing this server at a cloud database. Fields must have an approved scalar type or `string[]`. Grant filtering, sorting, and numeric aggregation separately. Set `max_filters` explicitly for compound queries. Unknown collections, nested paths, wildcard names and additional request fields are rejected. See [policy and security guidance](docs/security.md).

## Tests and development

| Command | Purpose |
| --- | --- |
| `make offline-check` | Run dependency-free tests on Python 3.9+ and check shell syntax without downloads |
| `make setup` | Resolve the initial lock if needed, sync with uv and initialize local secrets |
| `make dev` | Start FastAPI and MCP using the validated settings |
| `make test` | Run the tests that need no external services with a 90% coverage threshold over security, services, policy and utilities |
| `make test-mcp` | Exercise the official MCP client against the in-process ASGI app |
| `make emulator`, `make test-integration` | Start an isolated emulator, then seed and test it from another terminal |
| `make lint`, `make format`, `make typecheck` | Run Ruff checks, apply formatting or check types with Mypy |
| `make check` | Run lint, type checks and the tests that need no external services |
| `make verify-lock` | Require a committed, unmodified and current dependency lock |
| `make test-redis` | Verify shared counters with two clients and a disposable Redis container |
| `make test-container` | Build the image, start its default entry point and test real REST and MCP connections in an isolated container |
| `make release-check` | Check the lock, sync, run quality checks and exercise the emulator, Redis and runtime image |
| `make docker-build`, `make docker-up`, `make docker-down` | Build, start or stop the development stack |

Integration tests assume a fresh emulator without extra records. Stop a manually started emulator before running `make release-check`. CI uses `emulators:exec` and requires a committed lock even if a candidate was generated for testing. Production tests and IAM changes are excluded.

## Deployment and limits

- **Firebase IAM.** Use an independently audited dedicated reader with `roles/datastore.viewer` or narrower permissions. For local cloud development use ADC to impersonate that account. Attach it directly on Cloud Run. See [Firebase setup](docs/firebase.md).
- **Docker.** On Docker Desktop for Mac start the host emulator, then use `make setup`, `make docker-build` and `make docker-up`. The API is published on loopback. The optional Redis profile and private Cloud Run deployment are covered in [deployment](docs/deployment.md).
- **Data protection.** Server SDK access relies on IAM. Application policy cannot isolate collections from a compromised reader. Use a separate reporting project containing only data approved for the intended audience. Never include private values in document IDs. No arbitrary strings can be guaranteed free of sensitive data through pattern matching.
- **Billing.** Reads, empty queries, readiness checks, retries and index scans can incur charges. Projections reduce payload size. Aggregations consume index reads. A row cap cannot guarantee a maximum charge. Review [index requirements and costs](docs/firebase.md#costs-and-indexes).

## Repository layout

```text
app/
  api/v1/endpoints/     REST routes
  core/ middleware/     lifecycle, auth, limits, errors, audit
  database/ repositories/  reader contract and Firestore client
  mcp/tools/            SDK registration and typed tool adapters
  policies/ schemas/    allowlists and request/response models
  services/ utils/      shared operations, validation and cursors
config/                 reviewed collection definitions
scripts/                local setup and emulator-only seeding
tests/                  unit, security, integration and MCP tests
docs/                   design and operator guides
.codex/ .github/        project MCP example and CI
```

Read [architecture](docs/architecture.md) and [AGENTS.md](AGENTS.md) before changing authorization or database access.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Startup validation error | Verify both keys, demo host or cloud settings, and the path to the policy. Blank example keys fail closed. |
| HTTP 401 or 403 | Restart the client with the correct key. In cloud check audience, issuer, scope, origin and trusted HTTPS proxy handling. |
| HTTP 406 | Use an MCP client that advertises both JSON and event streams. Use `/mcp` without a trailing slash. |
| HTTP 422 or missing index | Check the schema tool, allowed sort, date format, index needs and aggregation cap. Narrow the range. |
| HTTP 503 or 504 | Check the emulator port, reader IAM, Redis, JWKS or Firestore availability and query latency. Correlate `X-Request-ID` with logs. |
| Empty page | Check seed data and filters. Sorting excludes records without the sort field. A full last page can lead to one empty continuation. |
| Lock absent or stale | Run `uv lock`, inspect the diff, run `uv sync --locked` and repeat the test suite. |
