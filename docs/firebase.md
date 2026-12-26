# Firebase and Firestore setup

## Local emulator

Run `make emulator` in the project directory. It selects only Firestore on `127.0.0.1:8080` with the fixed demo project. The local [rules](../firestore.rules) deny client SDK access. Server SDK requests use the emulator's administrative behavior. Keep this port local. Never deploy these rules or depend on them for cloud server authorization.

With an empty emulator running, run `make test-integration`. This seeds three synthetic products and three synthetic orders, checks readiness, verifies projection, paginates equal prices, tests filters, runs native count/sum/average, and executes an MCP read. Running `make seed` alone prepares the interactive demo. The seed helper uses literal loopback REST URLs, disables redirects and environment proxies, and rejects unexpected environment or project settings. It accepts no live endpoint argument. Restart an emulator without persisted data for a clean suite.

## Cloud prerequisites

Only proceed in an environment you are authorized to use. Have an administrator provision a dedicated reader for each project. Start with [Cloud Firestore IAM roles](https://firebase.google.com/docs/firestore/security/iam) and `roles/datastore.viewer`, scoped to the required database where supported. Remove broader roles inherited from organizations, folders, groups and project defaults. Consider a reviewed custom role for read-only queries. Disable service account key creation. A separate reporting project limits the effect of a compromised identity.

Use a separate staging database with synthetic records mirroring the reviewed schema. Configure the following in addition to the [OAuth settings](security.md#authorization).

```dotenv
APP_ENV=staging
FIREBASE_PROJECT_ID=approved-staging-id
EXPECTED_PROJECT_ID=approved-staging-id
FIRESTORE_DATABASE_ID=(default)
FIRESTORE_AUTH_MODE=impersonation
FIRESTORE_READER_SERVICE_ACCOUNT=report-reader@approved-staging-id.iam.gserviceaccount.com
FIRESTORE_EMULATOR_HOST=
AUTH_MODE=oauth
MCP_API_KEY=
ALLOWED_HOSTS=["reports.example.org"]
ALLOWED_ORIGINS=[]
JWT_ISSUER=https://issuer.example.org/
JWT_AUDIENCE=firestore-reporting
JWT_JWKS_URL=https://issuer.example.org/keys
READ_SCOPE=firestore.read
```

Replace the examples with reviewed values. Pin `EXPECTED_PROJECT_ID` through deployment configuration independently of the selected project. Supply `CURSOR_SIGNING_KEY` via a secret provider. Unset `GOOGLE_APPLICATION_CREDENTIALS` and remove any exported emulator override. Use `APP_ENV=production` only for the independently approved production target.

For local impersonation, an authorized developer needs permission to mint access tokens for only the reader service account, commonly via `roles/iam.serviceAccountTokenCreator` on that account. Use `gcloud auth application-default login` to set up source ADC. The application creates and refreshes impersonated credentials explicitly. Never pass user credentials directly to Firestore. Put local cloud access behind a trusted HTTPS reverse proxy and set `FORWARDED_ALLOW_IPS` to just its peer. Use `attached` on Cloud Run. Authentication failures stop startup.

## Staging IAM verification

An authorized administrator should inspect effective permissions for the reader using IAM Policy Troubleshooter against the staging database resource. Verify `datastore.entities.get` and `datastore.entities.list` are allowed. Check that create, update, delete, export, import, index management and policy changes are denied, including inherited bindings. Record the result separately from emulator tests. Verify a projected read and aggregate on synthetic staging records with the approved identity. Inspect the principal in cloud audit logs. Permission evaluation can be performed without writing any record. Never probe production with a write or use a privileged fallback.

## Costs and indexes

- Document reads, empty queries, retries and frequent readiness checks can incur charges. Smaller projections control transfer size. Firestore may also bill for scanned index entries. See [Firestore pricing](https://firebase.google.com/docs/firestore/pricing).
- Native [aggregations](https://firebase.google.com/docs/firestore/query-data/aggregation-queries) scan index entries. For standard non-vector pricing, index-entry reads are typically billed in batches of up to 1,000 with a minimum read for the aggregation. Confirm edition, current rates and free quota for your project. Numeric functions ignore nonnumeric values. Maintain consistent reporting field types.
- Aggregates have an underlying limit of `MAX_AGGREGATION_ROWS + 1` with a native count in the same query. The extra match detects overflow. No partial number is returned. Limits on matches do not cap scanned entries, cost or latency. Set budgets, monitor quotas, use narrow ranges, and cap replica count.
- Firestore may require composite indexes for equality plus sorting, range filters or aggregates. For latest active products review an index on `active` ascending, `created_at` descending and the corresponding document ID order. Completed order ranges may need `status` and `created_at`, plus an aggregate field. The emulator may accept queries a cloud index rejects. Review [query limitations](https://firebase.google.com/docs/firestore/query-data/queries) and provision indexes through authorized administration separately. The API does not create indexes or reveal console links to callers.
