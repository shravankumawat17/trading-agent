# Local PostgreSQL foundation verification

The G0 migration and repository tests use actual PostgreSQL. The Windows portable test server is a development-only instance of PostgreSQL 16.16 and does not require a system-wide service.

## Reproduce using the already acquired binary

In the main checkout run:

```powershell
.\infra\postgres-local.ps1 -Action Test -Port 55432
```

The existing portable binaries default to `.local/postgres-test-binary/runtime/bin`. The script creates a local isolated cluster when absent, a separate blank database per test invocation, and runs the database tests. The cluster binds to loopback with SCRAM authentication. Random credentials are stored in ignored `.local/`, not passed on command lines or printed. Only the shell invoking tests receives the password environment variable. `-Action TestAll` runs the entire backend suite with its database test enabled.

Separate worktrees may use the shared read-only binary directory while their database cluster and passwords remain local to each checkout. Select a distinct port per checkout:

```powershell
.\infra\postgres-local.ps1 -Action Test -Port 55433 -BinaryDirectory 'C:\projects\stock predictor\.local\postgres-test-binary\runtime\bin'
```

The test script retains its newly generated isolated database after execution for diagnosis; shut down its cluster with `-Action Stop`. Never use a financial or personal database URL in this test suite.

## Development binary provenance

The checksum-verified open-source Zonky PostgreSQL test distribution is published at [Maven Central](https://repo.maven.apache.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-windows-amd64/16.16.0/) and documented in its [source repository](https://github.com/zonkyio/embedded-postgres-binaries). It packages PostgreSQL server, initdb and pg_ctl without the client executables. The G0 tests use psycopg for SQL. The archive used here was `embedded-postgres-binaries-windows-amd64-16.16.0.jar`, verified against the published SHA-1 `7ee198f7df8f1a400e68de743060252fb4bfeea2`; the checked local artifact SHA-256 is `f9244f7a47415f8b777b6113b59209033de598965340926d992a70dcf3f557ad`. The binaries and archives are ignored and not part of the repository.

To recreate the portable runtime on another machine, download the pinned JAR from that Maven Central listing and verify the hashes above. Extract the JAR's included `postgres-windows-x86_64.txz`, then extract that archive into the destination runtime directory (e.g. with Python zipfile and Windows tar). Verify `bin/postgres.exe --version`. Alternatively use an installed compatible PostgreSQL runtime with `-BinaryDirectory`.

## Migration and compatibility

`backend/migrations/versions/0001_g0.py` creates the frozen schema defined in `research_app.db.schema_v1`. Do not edit the historical schema after baseline; add a new migration. G0 contains the users, sessions, research runs, messages, run requirements, tasks/dependencies/attempts and ordered event foundations. Application-level task graph validation, leases, fencing, budget reservation, evidence publication and other C1-C4 business services are deliberately future CORE lane work.

Alembic accepts a local `DATABASE_URL` or its programmatic sqlalchemy.url config value. The fixture API can run independently without a database; the G0 DB contract and test prove migrations and durable owner-scoped run/event persistence. The completed workflow is a later CORE milestone.
