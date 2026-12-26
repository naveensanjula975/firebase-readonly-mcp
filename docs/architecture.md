# Architecture

`app.main:create_app` creates the FastAPI application. The lifespan loads the policy before opening clients. It owns the Firestore channel, HTTPX JWKS client, optional Redis pool, shared services and the SDK session manager. An exit stack releases them in reverse order when startup fails or shutdown begins. Run one database environment per process because the Firestore SDK reads emulator configuration from the process environment.

## Request lifecycle

1. The ASGI boundary generates a new request ID, checks Host and Origin, and enforces HTTPS in OAuth mode for authenticated traffic. Public liveness and local development documentation have fixed paths.
2. Authentication produces a pseudonymous client identifier. A shared limiter accounts for authenticated requests, including MCP initialization and discovery. The boundary checks body sizes even when transfer encoding is chunked.
3. FastAPI binds REST parameters. The official [MCP Python SDK v1](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x) handles initialization, negotiation, listing and calls. Its stateless session manager serves an exact inner route on a final root mount. POST responses use JSON. GET and DELETE on the MCP endpoint return 405.
4. Strict Pydantic models validate arguments on both paths. `CollectionService` authorizes a collection, `QueryService` validates operators and ordering, and `DocumentService` binds cursors and filters records. Only the repository constructs SDK references.
5. The repository acquires one semaphore slot within a single timeout. Only service unavailability triggers one retry after 100 ms. Explicit per-RPC deadlines and disabled default retries keep control in one layer.
6. Results pass through an allowlist and type checks. The middleware buffers bounded JSON responses before sending headers, adds `X-Request-ID` and `Cache-Control: no-store`, and records a structured audit event. Tool errors can have HTTP 200 and an error outcome.

## Design trade-offs

The supported transport is stateless Streamable HTTP with JSON replies. The service has no SSE subscription, cross-request tool state, raw database passthrough, client-chosen projections or data cache. The [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) describes negotiation and origin checks.

Cursors carry the last document ID and optional allowed sort value. Their HMAC also covers the policy, project, database, principal, read scope and normalized request excluding the cursor. Every full page returns a continuation so the server never fetches a 51st record to probe for more. An exact multiple can end with an empty page. Each request sees Firestore at its own read time. Concurrent changes can move records between pages.

Use `create_app(settings, reader)` for tests. The injected reader implements `app.database.protocols.Reader`. Production creation uses `FirestoreRepository` and never substitutes test data on errors.
