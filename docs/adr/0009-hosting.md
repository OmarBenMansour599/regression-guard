# ADR 0009: Hosting: one container image, a hosted history database, a local dashboard

Status: Accepted (2026-11-27). Implemented 2026-12-03:
- 10a: container and compose;
- 10b: Neon history;
- 10c: scans and Dependabot, plus pooled Neon connections;
- 10d: `docs/runbook.md` and `SECURITY.md`.

## Context
Phase 8 delivered a local dashboard over a local SQLite history. The daily monitor keeps its history in the GitHub Actions cache, which is best-effort and invisible to the dashboard. The technical plan's Phase 10 lists containers, a hosted database, security scans and a login.

## Decision
- **One image** (`Dockerfile`) for the CLI, the API and the built dashboard:
  - multi-stage build (Node only builds; the runtime is `python:3.14-slim`);
  - base images pinned by digest;
  - uv mounted at build time, never copied;
  - runs as a non-root user (uid 10001), with `/data` as the only writable path;
  - health check on `/api/health`.
- **The dashboard stays local** (owner's choice A): no login, no public hosting. Inside a container the server must listen on `0.0.0.0`. That is refused unless `REGGUARD_SERVE_BIND_ALL=true` (set only by the image); the port is published on `127.0.0.1` only, and the Host-header check stays.
- **`docker compose`**: Postgres (no published port) plus the dashboard (read-only root filesystem, all capabilities dropped, `no-new-privileges`). The local database password comes from `.env` (`REGGUARD_LOCAL_PG_PASSWORD`), never from the repository.
- **Hosted history** (10b): Neon Postgres, shared by the daily monitor and local runs (owner's choice: one history). PR gate runs stay throwaway. TLS required; a dedicated database role; connection string only in `.env` and GitHub secrets.
- **Supply chain** (10c): pip-audit, npm audit, Trivy (image), gitleaks (history), CodeQL, Dependabot.

## Consequences
+ One reproducible artifact; the same image runs locally and in CI.
+ The dashboard can show monitor and gate history once 10b is in place, still without any public exposure.
- Two ways to run the dashboard (Python on Windows, or Docker): the docs cover both.
- An online dashboard would need a login, HTTPS and a host: deliberately not built until someone else needs access.
