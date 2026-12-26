# Deployment

## Local Docker Desktop

Generate and review `uv.lock` with `make setup`. Start the host emulator on macOS with `make emulator`. In another terminal use the following commands.

```sh
make seed
make docker-build
make docker-up
docker compose ps
curl -fsS http://127.0.0.1:8000/health
make docker-down
```

The local Compose API targets `host.docker.internal:8080`. Docker Desktop must be able to reach the host's loopback service. If unavailable, keep the emulator on loopback and use `make dev` on the host. The Dockerfile installs only locked runtime packages in the build stage, copies a small allowlist of runtime paths, and runs as UID 10001. It omits the seed script, local settings, tests and development tools. The image health probe uses `127.0.0.1`, so include this hostname when using that probe.

For local shared limits, set `REDIS_ENABLED=true` in `.env` and run the following. Redis has no published host port. Restore `REDIS_ENABLED=false` before returning to a single-process development instance.

```sh
docker compose --profile redis up -d --wait redis
docker compose --profile redis up -d --build api
make docker-down
```

## Release checks

Run `make release-check` from a checkout containing the reviewed lock. It needs Python 3.12, uv, Node, Java and Docker. Use an idle emulator port 8080. The test suite uses synthetic data exclusively. Container tests start disposable containers and publish only Redis on a random loopback port. The application image runs with its real entry point on a read-only filesystem with external networking disabled. The smoke test verifies authentication, MCP initialization, read-only annotations and matching REST and MCP collection discovery. The separate emulator suite verifies database operations.

## Private Cloud Run checklist

This repository does not provision infrastructure. Carry out cloud work only after authorization. Do not use the development Compose environment for cloud deployment.

1. Complete [IAM review and staging checks](firebase.md). Use separate staging and production projects and policies. Audit every public field and ID. Build the image from a reviewed lock and code revision, scan it and deploy by immutable digest.
2. Configure Cloud Run with a named dedicated Firestore reader as the runtime service account. Use `FIRESTORE_AUTH_MODE=attached`. A process with the Cloud Run `K_SERVICE` variable rejects emulator and impersonation modes before loading credentials. Keep unauthenticated invocation disabled. Restrict ingress and grant Cloud Run Invoker only to the approved gateway identity. Keep deployment permissions separate from the runtime identity.
3. Set the [cloud environment](firebase.md#cloud-prerequisites) including `APP_ENV`, expected project and database, reader email, `AUTH_MODE=oauth`, issuer, audience and JWKS. Set the emulator variable empty. Do not supply a static bearer key or ADC file. Inject `CURSOR_SIGNING_KEY` and the authenticated TLS `REDIS_URL` from Secret Manager with access limited to those secrets. Set `REDIS_ENABLED=true` for multiple replicas.
4. Leave `APP_HOST=0.0.0.0` inside the container. The entry point honors Cloud Run's `PORT` variable. Use a managed HTTPS endpoint. The trusted ingress must replace incoming forwarded headers. Set `FORWARDED_ALLOW_IPS` only for verified proxy peer IPs or restricted networks. A wildcard fails validation. Uvicorn ignores proxy headers by default in this project. Allow only the actual upstream Host header and reviewed HTTPS origins. Verify that direct callers cannot forge the scheme.
5. Set memory, concurrency, min/max instances, request timeouts and quotas to match the connection and read budgets. Use a TCP startup probe or configure the allowed Host for `/health`. Check authenticated readiness separately. Monitor response size rejections, latency, denied calls, index errors and billing. Roll back to a reviewed image and secret version if validation fails.

## Authenticated Codex access

Use a private gateway reachable over the approved network. Authenticate the user to the gateway and forward their audience-restricted access token in `Authorization: Bearer …`. The gateway obtains its own Cloud Run identity token for the target service URL and supplies it in `X-Serverless-Authorization`. Overwrite any caller-supplied copy of that header. This keeps Cloud Run invocation identity separate from user scope enforcement. See [Cloud Run service-to-service authentication](https://cloud.google.com/run/docs/authenticating/service-to-service).

The gateway must retain MCP Accept, Content-Type, protocol version, response status and content negotiation. Forward only to the exact upstream `/mcp`. Inject the user's short-lived access token into `REPORTS_ACCESS_TOKEN` through the approved login or secret tool and register the private URL.

```sh
codex mcp add firebase_reports --url https://reports.example.org/mcp --bearer-token-env-var REPORTS_ACCESS_TOKEN
codex mcp list
```

Replace the example URL with your approved gateway. Restart Codex after token renewal. Verify tool discovery and a permitted read in authorized staging. Test rejection of missing credentials and incorrect scopes. Application-level token checks complement the private gateway.
