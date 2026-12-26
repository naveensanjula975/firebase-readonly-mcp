# REST reference

All paths are relative to `http://127.0.0.1:8000` in development. Send `Authorization: Bearer <token>` on every data request. POST operations accept `application/json`. Responses carry `X-Request-ID`. Development publishes `/docs`, `/redoc` and `/openapi.json`.

| Method and path | Input | Result |
| --- | --- | --- |
| GET `/health` | Public liveness | `{"status":"ok"}` |
| GET `/ready` | Authenticated | A projected read of at most one record, then `{"status":"ready"}` |
| GET `/api/v1/collections` | None | `collections` with names and descriptions |
| GET `/api/v1/collections/{name}/schema` | Approved name | Field types, supported operators, sort and aggregation grants and limits |
| GET `/api/v1/collections/{name}/documents/{id}` | One safe ID | `id` and projected `fields` |
| GET `/api/v1/collections/{name}/documents` | Optional `limit`, `cursor`, `order_by`, `direction` | `documents` and nullable `next_cursor` |
| POST `/api/v1/query` | Page arguments plus `collection` and optional `filters` | Same page format |
| POST `/api/v1/aggregate` | `collection`, `operation`, optional `field` and `filters` | `operation`, `field` and `value` |

## Query example

```json
{
  "collection": "orders",
  "filters": [
    {"field": "status", "op": "==", "value": "completed"},
    {"field": "created_at", "op": ">=", "value": "2026-01-01T00:00:00Z"},
    {"field": "created_at", "op": "<", "value": "2026-02-01T00:00:00Z"}
  ],
  "order_by": "created_at",
  "direction": "desc",
  "limit": 20
}
```

Repeat exactly the same arguments with the previous `next_cursor` as `cursor`. Stop on null. Default order is document ID ascending, or the inequality field for a range. Ties use document ID in the same direction.

- Filters use AND. The schema lists supported fields and operators. Operators are `==`, `!=`, `>`, `>=`, `<`, `<=`, `in` and `array-contains`. Use one nonempty list of up to ten homogeneous scalars with `in`. Use one scalar string with `array-contains`.
- Use at most one `in` or `array-contains` across the whole request. At most one field can use inequality operators. It must be sortable and match the explicit sort. A lower and upper bound on that field are the only allowed repeat. The policy can limit filters further.
- Date filters accept RFC 3339 with uppercase T, a timezone and up to six fractional digits. Responses use UTC. Strings are printable and at most 256 characters. Numbers must be finite. Integers fit signed 64 bits. IDs contain up to 128 ASCII letters, digits, underscores, dots and hyphens, with no leading dot or reserved double-underscore form.
- For a filtered count replace page arguments with `"operation":"count"`. Omit `field`. Sum and average require a policy-approved numeric field. An empty average returns null. Over-cap aggregates are rejected.

## Errors

REST errors include a stable `error` code and `request_id`. For example, an inaccessible collection returns `{"error":"access_denied","request_id":"…"}`.

| Status | Meaning |
| --- | --- |
| 400 | Invalid cursor, malformed or duplicate header, or bad host |
| 401 | Missing, invalid or expired bearer token |
| 403 | Scope, policy, origin or HTTPS requirement failed |
| 404 | Missing document or unrecognized path |
| 408 | The request body exceeded its upload deadline |
| 413 / 415 | Request too large or unsupported content type |
| 422 | Invalid arguments, unsupported combination, missing index or aggregate cap |
| 429 | Rate limit reached. Observe `Retry-After` |
| 500 / 502 | Unexpected error, invalid upstream record or oversized response |
| 503 / 504 | Dependency unavailable or deadline exceeded |

Narrow the request on a size or aggregation error. Never interpret a failed request as an empty collection or zero result.
