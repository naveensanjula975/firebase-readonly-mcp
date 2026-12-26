# Security model

## Trust boundary

Cloud Firestore server libraries authorize requests as the database identity through IAM. Application policy narrows what this API returns. A principal with direct access to the reader identity may bypass those limits. Treat every allowed document ID, description, field, sortable value and aggregate as visible to everyone with the configured read scope. There is no tenant or row-level isolation. Separate reporting projects and separately authorized instances are appropriate for distinct audiences.

The runtime exposes only read methods. Emulator seeding is deliberately separate. Keep source credentials, Redis and policy edit rights away from callers. Do not use Owner, Editor, Firebase Admin, writable database roles or downloadable service account keys.

## Authorization

| Environment | User credential | Database credential |
| --- | --- | --- |
| Development | High-entropy bearer key checked in constant time | Anonymous local emulator credentials |
| Authorized local access to staging or production | HTTPS and signed JWT access token | ADC used only for impersonating the named reader |
| Cloud Run | Private authenticated ingress plus signed JWT access token | Dedicated attached metadata identity checked against the expected email |

Use a confidential issuer that publishes RSA signing keys via a trusted HTTPS JWKS URL. Configure `JWT_ISSUER`, a distinct API `JWT_AUDIENCE` and `JWT_JWKS_URL`. Tokens need RS256, a known `kid`, matching issuer and audience, nonempty subject, unexpired `exp` and a space-separated `scope` containing `firestore.read` by default. Restrict the audience to access tokens. Identity provider login, token refresh, revocation and client registration belong to the gateway or identity provider. The API validates presented tokens. It does not offer an interactive OAuth flow.

JWKS keys are cached in memory for five minutes. Publish new keys before signing with them. The server accepts public RSA verification keys of at least 2048 bits and rejects ambiguous key IDs. The configured endpoint must support identity encoding and return at most 128 keys in 256 KiB. Redirects are disabled. Concurrent refreshes share a five-second deadline. A failed refresh returns 503 and prevents repeated fetches for five seconds. Expired keys cannot be used during an outage. Unknown key IDs return 401.

Protect the JWKS provider and add upstream authentication attempt limits. The application charges authenticated traffic by issuer and subject, including tool discovery. All local requests using the same key share one bucket. Use Redis across workers and replicas. Configure Redis with TLS, credentials and restricted access. Failure to reach it prevents startup or returns 503.

Deny direct access to the upstream container and restrict proxy peers. Keep explicit hostnames without ports in `ALLOWED_HOSTS`. Origins include scheme and any port and must match exactly. Use `[]` for an entirely nonbrowser client population. Leave `FORWARDED_ALLOW_IPS` empty unless traffic passes through a trusted proxy that replaces forwarded headers. Use comma-separated literal IPs or narrow CIDR blocks without spaces. Wildcards and all-network CIDRs fail startup. In OAuth mode all external requests require HTTPS, including public liveness. An HTTP liveness probe from 127.0.0.1 to the same loopback host is permitted for Docker. Public liveness returns only a constant status. Readiness consumes a database read and needs a credential. Development documentation is unauthenticated. Staging and production disable it.

Request uploads have a total `REQUEST_BODY_TIMEOUT_SECONDS` deadline, default 10 seconds. The server checks declared and streamed lengths, rejects ambiguous framing, and responds with 408 on timeout. Set ingress limits for the initial connection, request headers, concurrent requests and unauthenticated traffic. The body deadline begins after authorization.

## Policy review

The JSON object in [collections.json](../config/collections.json) maps approved top-level names to these settings.

| Setting | Meaning |
| --- | --- |
| `description` | Public schema text reviewed by the operator |
| `fields` | Approved output names and types, one of `string`, `string[]`, `boolean`, `number` or `datetime` |
| `filterable_fields` | Fields that callers may compare. Inequalities also require sorting approval |
| `sortable_fields` | Approved order fields. Array sorting is disabled |
| `aggregatable_fields` | Approved numeric fields for sum or average |
| `allowed_aggregations` | Subset of `count`, `sum` and `average` |
| `max_filters` | Per-query limit from zero to five, default one |
| `max_limit` | Page size from one to fifty |

Empty or duplicate policies, unsafe names, unknown referenced fields and inconsistent grants fail startup. New fields remain invisible until reviewed. Reads request field projections, and output filtering runs again independently. Missing fields are omitted. Unsupported values and obvious secret patterns fail the record. Numeric aggregates rely on Firestore's treatment of stored types. Enforce schema and content quality in the reporting pipeline.

Never approve passwords, credentials, tokens, personal details, payment cards, free-form private notes or sensitive document IDs. Heuristic checks cannot recognize all secrets, personal information or disguised values. Use synthetic or pre-redacted data, restrict aggregates that allow inference through narrow filters, and consider a dedicated reporting project with safe IDs and typed values. Records can also contain prompt injection. Treat database text strictly as data.

## Operations

- Rotate local keys independently. Changing `CURSOR_SIGNING_KEY` invalidates all issued cursors. Generate at least 32 random bytes and use the same signing key across replicas. Signed cursors are readable by their holders.
- Audit events contain request ID, actor hash prefix, route or tool name, outcome, HTTP status and elapsed time. No document, bearer token, raw path, query argument or exception text is needed. Limit log access and retention. Configure upstream infrastructure to redact headers, bodies and URLs too.
- Alert on spikes in denials, 429s, aggregate cap failures, timeouts, missing indexes and new role grants. Review database audit logs and billing separately. Rate limits and concurrency controls reduce exposure but cannot prevent every expensive scan.
- For a suspected leak revoke access, rotate keys, restrict ingress, preserve sanitized audit events, and review actual reporting data and inherited IAM permissions before restoring access.
