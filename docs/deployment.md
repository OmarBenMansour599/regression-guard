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

## 3. The hosted history database (Neon)

One history shared by the daily monitor and your local runs, so your local dashboard shows the monitor's runs and drift too. PR gate runs stay throwaway. Neon's free plan is enough: 1 GB (about 30,000 runs) and 100 compute-hours a month. It sleeps after 5 idle minutes and wakes in about a second.

### Set it up (once, about 10 minutes)
Neon's screens change from time to time; the steps stay the same.

1. **A dedicated role and database.** In your Neon project, open **Roles** and add a role named `regguard`. Then open **Databases** and add a database named `regguard`, owned by `regguard`. RegressionGuard then uses its own account rather than the project owner's.
2. **Copy the connection string.** Click **Connect**, choose database `regguard` and role `regguard`, and **turn connection pooling off** (RegressionGuard opens short direct connections). Copy the string, which looks like `postgresql://regguard:…@ep-….neon.tech/regguard?sslmode=require&channel_binding=require`.
   - It contains a password: **never paste it in a chat, an issue or a commit**.
   - It can be pasted exactly as given. RegressionGuard switches to its driver itself, and refuses any unencrypted connection to a remote database.
3. **On your PC.** Add it to `.env`: `REGGUARD_DATABASE_URL=<the string>`. Then, from `backend/`:
   ```powershell
   uv sync --extra postgres                       # the Postgres driver (works under Smart App Control)
   uv run python -m regguard db upgrade           # create the tables
   uv run python -m regguard history import       # copy your existing local runs into it
   uv run python -m regguard history list         # check
   ```
4. **For the daily monitor.** On GitHub: **Settings → Secrets and variables → Actions → New repository secret**, name `REGGUARD_DATABASE_URL`, the same string. Then **Actions → RegressionGuard monitor → Run workflow** once. Its log shows "History: hosted database", and the run appears in your dashboard.

Without the secret, the monitor keeps working with its SQLite file in the Actions cache.

### Good to know
- **Speed and region.** Every query crosses the network, so the region matters: pick the Neon region closest to you (from North Africa or Europe, `eu-central-1` Frankfurt). Measured from the owner's PC to `us-east-1` (113 ms per round trip), dashboard requests take 0.1 to 0.6 s. Three things keep them that low:
  - connections are pooled and reused for the whole process (opening one costs about 2.5 s);
  - read queries skip transactions (autocommit), while writes keep them;
  - lists never download full run results.
- **If Neon is unreachable**, a run still completes: recording the history becomes a warning, after a 10-second connection timeout.
- **Rotating the password.** In Neon, reset the `regguard` role's password, then update `.env` and the GitHub secret. The old password stops working at once.
- **Backups.** Neon keeps a short restore window on the free plan. The run files in `runs/` and in the monitor's artifacts are the other copy: `history import` can rebuild the database from them.
- **The dashboard in Docker against Neon:** `docker run --rm -p 127.0.0.1:8000:8000 -e REGGUARD_DATABASE_URL regressionguard` passes the variable from your shell without writing its value in the command.

## In CI

The `container` job builds the image, starts it with the hardened flags, and checks:
- it becomes healthy;
- it serves the dashboard and the API;
- it refuses foreign host names;
- it runs as uid 10001;
- it contains no `.env` and no build tools.
