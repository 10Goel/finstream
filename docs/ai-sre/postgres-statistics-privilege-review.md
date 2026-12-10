# FinStream AI-SRE PostgreSQL Statistics Privilege Review

**Review date:** 10 December 2026
**Environment:** Local kind-finstream cluster
**Branch:** `feature/ai-sre-agent`

## Scope

Review whether the dedicated AI-SRE diagnostic database role requires the PostgreSQL predefined role `pg_read_all_stats`.

## Verified implementation

The diagnostic identity is `finstream_ai_sre`, connecting to the `finstream` database.

The live privilege inspection confirmed:

- The diagnostic session is read-only.
- The database role does not have SUPERUSER, CREATEDB, CREATEROLE, REPLICATION, or BYPASSRLS privileges.
- SELECT on `public.transactions` is allowed.
- INSERT, UPDATE, and DELETE on `public.transactions` are denied.
- Database and public-schema CREATE privileges are denied.
- `pg_read_all_stats` membership is active and usable.

## Connection statistics implementation

`PostgresDiagnosticTool.get_connection_statistics()` queries `pg_stat_activity` using a predefined aggregate query.

The query filters by the current database, groups sessions by their reported state, and returns counts as structured evidence.

The investigation evidence collector invokes this diagnostic method.

## Statistics privilege assessment

The `pg_read_all_stats` role provides broader statistics visibility than the current connection-count query explicitly requests.

The live audit observed no sessions belonging to other database roles during the sampled interval.

Consequently, this audit has not demonstrated whether removing `pg_read_all_stats` would preserve the accuracy of cross-role connection-state monitoring.

## Decision

**Retain the current grant pending further validation.**

No PostgreSQL role membership, privileges, production SQL queries, or deployed configuration are changed as part of this review.

## Remaining verification

- Confirm focused PostgreSQL diagnostic tests pass.
- Evaluate whether cross-role session-state visibility is required.
- Test reduced privileges in an isolated environment before changing the live database role.
- Review information exposure associated with broader statistics access.
- Record the final least-privilege decision.

## Safety boundaries

The AI-SRE investigation service remains separate from write-capable remediation.

The manually activated alert worker remains suspended.

No autonomous remediation is authorized by this review.

The `feature/ai-sre-agent` branch is not approved for merging into `main` by this checkpoint alone.
