# Deployment: container image and history database

RegressionGuard has two parts:
- the **CLI**, which runs evaluations: on your PC, in the PR gate and in the daily monitor;
- the **dashboard**, a local, read-only view of the history.

Both ship in one container image. The dashboard is never exposed to the network: it has no login and shows email text (ADR 0007, ADR 0009).

## 1. The image

```powershell
docker build -t regressionguard .
docker run --rm -p 127.0.0.1:8000:8000 -v regguard-data:/data regressionguard
```

Open http://127.0.0.1:8000. By default the history is a SQLite file in the `regguard-data` volume.

What the image is:
- **Two build stages:** Node builds the dashboard, then a slim Python 3.14 image runs it. Node, npm and uv are not in the final image (about 380 MB).
- **Base images pinned by digest.** Dependabot proposes updates as pull requests.
- **Runs as user `regguard` (uid 10001), not root.** All writable state lives in `/data`; the rest of the filesystem can be read-only.
- **No secrets inside.** `.dockerignore` keeps `.env` out of every build, and CI checks that the image contains no `.env` file.
- **A health check** calls `/api/health` every 30 seconds.

**Why `0.0.0.0` inside the container.** A container's own `127.0.0.1` is not your PC's, so the server must listen on all interfaces *inside* it. `regguard serve --host 0.0.0.0` is refused everywhere except where `REGGUARD_SERVE_BIND_ALL=true`, which only the image sets. **Always publish the port on your machine's loopback**: `-p 127.0.0.1:8000:8000`, never `-p 8000:8000`, which would expose it to your network. The server also refuses requests that do not address it as `127.0.0.1` or `localhost`.

**Hardened run flags** (the CI job uses them):
```powershell
docker run --rm -p 127.0.0.1:8000:8000 --read-only --tmpfs /tmp --cap-drop ALL `
  --security-opt no-new-privileges:true -v regguard-data:/data regressionguard
```

## 2. The full local stack (Postgres + dashboard)

```powershell
docker compose up --build      # then open http://127.0.0.1:8000
docker compose down            # stop; add -v to delete its data
```

It needs one line in `.env`: `REGGUARD_LOCAL_PG_PASSWORD=<any long random value>`. That database lives in a container volume, has no published port, and only the dashboard can reach it. On start, the dashboard creates or upgrades the tables (`regguard db upgrade`), then serves.

To run a CLI command against this stack:
```powershell
docker compose exec dashboard regguard history list
```

## 3. The hosted history database

*Phase 10b.* A hosted Postgres (Neon) shared by the daily monitor and your local runs, so the dashboard shows the whole history.

## In CI

The `container` job builds the image, starts it with the hardened flags, and checks:
- it becomes healthy;
- it serves the dashboard and the API;
- it refuses foreign host names;
- it runs as uid 10001;
- it contains no `.env` and no build tools.
