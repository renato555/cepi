#!/usr/bin/env python3
"""CEPI dev environments.

An environment is one git worktree with its own branch, its own running backend and frontend on
ports that don't clash, and its own pair of PostgreSQL databases (dev and test) in the shared
`cepi-postgres` container. The main checkout is the environment `main` (slot 0); the others live in
`.worktrees/<name>`. A git-ignored registry in the main checkout, `.dev/environments.json`, records
them. Each worktree keeps its generated settings, PID files and logs in its own `.dev/` folder.

Standard library only, so it runs with plain `python3` in any worktree. Used by the `/dev-start`
skill; run `python3 .claude/skills/dev-start/cepi_env.py --help` for the commands.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

PG_CONTAINER = "cepi-postgres"
PG_IMAGE = "postgres:17"
PG_VOLUME = "cepi-pgdata"
PG_PORT = int(os.environ.get("CEPI_PG_PORT", "5433"))
PG_USER = PG_PASSWORD = "cepi"

API_PORT_BASE = 8100
WEB_PORT_BASE = 5200
MAX_SLOTS = 100

MAIN_ENV = "main"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class EnvError(Exception):
    """A problem to report to the user, without a traceback."""


# --- git and paths -----------------------------------------------------------------------------


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise EnvError(f"`{' '.join(cmd)}` failed: {detail}")
    return result


def git(*args: str, cwd: Path | None = None, check: bool = True) -> str:
    return run(["git", *args], cwd=cwd, check=check).stdout.strip()


def main_root() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent


def current_root() -> Path:
    return Path(git("rev-parse", "--show-toplevel")).resolve()


def worktrees_dir() -> Path:
    return main_root() / ".worktrees"


def main_branch() -> str:
    return "master"


# --- registry ----------------------------------------------------------------------------------


def registry_path() -> Path:
    return main_root() / ".dev" / "environments.json"


@contextlib.contextmanager
def registry(write: bool = False):
    """Yield the registry dict under an exclusive lock; save it on exit if `write`."""
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = json.loads(path.read_text()) if path.exists() else {}
        data.setdefault("version", 1)
        data.setdefault("environments", {})
        yield data
        if write:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2) + "\n")
            tmp.replace(path)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def free_slot(data: dict) -> int:
    taken = {env["slot"] for env in data["environments"].values()}
    for slot in range(1, MAX_SLOTS):
        if slot not in taken and port_free(API_PORT_BASE + slot) and port_free(WEB_PORT_BASE + slot):
            return slot
    raise EnvError("No free slot for a new environment; delete one first.")


def register(data: dict, name: str, path: Path, branch: str, slot: int | None = None) -> dict:
    env = {
        "path": str(path),
        "branch": branch,
        "slot": free_slot(data) if slot is None else slot,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    data["environments"][name] = env
    return env


def env_for_path(path: Path) -> tuple[str, dict]:
    """The environment of a worktree, registering it on first use."""
    with registry(write=True) as data:
        for name, env in data["environments"].items():
            if Path(env["path"]) == path:
                return name, env
        if path == main_root():
            if MAIN_ENV in data["environments"]:
                raise EnvError(f"`{MAIN_ENV}` is registered for another path; fix the registry.")
            return MAIN_ENV, register(data, MAIN_ENV, path, current_branch(path), slot=0)
        name = base = re.sub(r"[^a-z0-9-]+", "-", path.name.lower()).strip("-")[:36] or "env"
        n = 2
        while name in data["environments"]:
            name, n = f"{base}-{n}", n + 1
        return name, register(data, name, path, current_branch(path))


def env_by_name(name: str) -> dict:
    with registry() as data:
        if name not in data["environments"]:
            known = ", ".join(sorted(data["environments"])) or "none"
            raise EnvError(f"No environment named `{name}`. Known: {known}.")
        return data["environments"][name]


def current_branch(path: Path) -> str:
    return git("branch", "--show-current", cwd=path) or "(detached)"


# --- per-environment facts ---------------------------------------------------------------------


def api_port(env: dict) -> int:
    return API_PORT_BASE + env["slot"]


def web_port(env: dict) -> int:
    return WEB_PORT_BASE + env["slot"]


def db_names(name: str) -> tuple[str, str]:
    base = "cepi_" + name.replace("-", "_")
    return base, base + "_test"


def db_url(db: str) -> str:
    return f"postgresql+psycopg://{PG_USER}:{PG_PASSWORD}@127.0.0.1:{PG_PORT}/{db}"


def dev_dir(env: dict) -> Path:
    return Path(env["path"]) / ".dev"


def secrets_path() -> Path:
    """Git-ignored secrets shared by all environments (Google OAuth client, ALLOWED_EMAILS)."""
    return main_root() / ".dev" / "secrets.env"


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; comments, blanks and an `export ` prefix are skipped, quotes stripped."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        line = line.strip().removeprefix("export ").strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def write_env_file(name: str, env: dict) -> bool:
    """Write `.dev/env`; True if its content changed."""
    dev_db, test_db = db_names(name)
    path = dev_dir(env) / "env"
    path.parent.mkdir(exist_ok=True)
    generated = {
        "CEPI_ENV": name,
        "CEPI_API_PORT": str(api_port(env)),
        "CEPI_WEB_PORT": str(web_port(env)),
        # The origin the browser uses; Google's redirect URI is built from it.
        "CEPI_PUBLIC_URL": f"http://localhost:{web_port(env)}",
        "DATABASE_URL": db_url(dev_db),
        "TEST_DATABASE_URL": db_url(test_db),
    }
    shared = {k: v for k, v in read_env_file(secrets_path()).items() if k not in generated}
    if "GOOGLE_CLIENT_ID" not in shared:
        print(
            f"Note: no GOOGLE_CLIENT_ID in {secrets_path()}, so Google sign-in is off. See "
            "'Secrets' in .claude/skills/dev-start/SKILL.md."
        )
    # Signs the short-lived OAuth state cookie; kept across restarts unless secrets.env sets one.
    session_secret = (
        shared.pop("SESSION_SECRET", "")
        or read_env_file(path).get("SESSION_SECRET")
        or secrets.token_urlsafe(32)
    )
    lines = [
        f"# Written by cepi_env.py (/dev-start) for environment `{name}`. Don't edit; run /dev-start.",
        *(f"{k}={v}" for k, v in generated.items()),
        f"# Copied from {secrets_path()}; never commit.",
        *(f"{k}={v}" for k, v in shared.items()),
        f"SESSION_SECRET={session_secret}",
    ]
    content = "\n".join(lines) + "\n"
    old = path.read_text() if path.exists() else None
    path.write_text(content)
    path.chmod(0o600)
    return content != old


# --- postgres ----------------------------------------------------------------------------------


def psql(sql: str, db: str = "postgres") -> str:
    cmd = ["docker", "exec", PG_CONTAINER, "psql", "-U", PG_USER, "-d", db, "-tAc", sql]
    return run(cmd).stdout.strip()


def ensure_postgres() -> None:
    if not shutil.which("docker"):
        raise EnvError("Docker is not installed; it runs the shared PostgreSQL container.")
    state = run(["docker", "inspect", "-f", "{{.State.Running}}", PG_CONTAINER], check=False)
    if state.returncode != 0:
        print(f"Creating the {PG_CONTAINER} container ({PG_IMAGE}, port {PG_PORT})…")
        run([
            "docker", "run", "-d", "--name", PG_CONTAINER, "--restart", "unless-stopped",
            "-e", f"POSTGRES_USER={PG_USER}", "-e", f"POSTGRES_PASSWORD={PG_PASSWORD}",
            "-p", f"127.0.0.1:{PG_PORT}:5432", "-v", f"{PG_VOLUME}:/var/lib/postgresql/data",
            PG_IMAGE,
        ])  # fmt: skip
    elif state.stdout.strip() != "true":
        run(["docker", "start", PG_CONTAINER])
    for _ in range(60):
        ready = ["docker", "exec", PG_CONTAINER, "pg_isready", "-q", "-U", PG_USER, "-h", "127.0.0.1"]
        if run(ready, check=False).returncode == 0:
            return
        time.sleep(0.5)
    raise EnvError(f"{PG_CONTAINER} did not become ready; see `docker logs {PG_CONTAINER}`.")


def database_exists(db: str) -> bool:
    return psql(f"SELECT 1 FROM pg_database WHERE datname = '{db}'") == "1"


def ensure_databases(name: str) -> None:
    for db in db_names(name):
        if not database_exists(db):
            psql(f'CREATE DATABASE "{db}"')
            print(f"Created database {db}.")


def drop_databases(name: str) -> None:
    for db in db_names(name):
        psql(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')


# --- processes ---------------------------------------------------------------------------------

SERVICES = ("backend", "frontend")


def pid_file(env: dict, service: str) -> Path:
    return dev_dir(env) / f"{service}.pid"


def log_file(env: dict, service: str) -> Path:
    return dev_dir(env) / f"{service}.log"


def running_pid(env: dict, service: str) -> int | None:
    """The PID of the service if it is alive and belongs to this worktree."""
    path = pid_file(env, service)
    if not path.exists():
        return None
    try:
        pid = int(path.read_text().strip())
        os.kill(pid, 0)
    except (ValueError, ProcessLookupError, PermissionError):
        path.unlink(missing_ok=True)
        return None
    with contextlib.suppress(OSError):  # /proc is Linux-only; elsewhere trust the PID
        if os.readlink(f"/proc/{pid}/cwd") != str(Path(env["path"]) / "app" / service):
            path.unlink(missing_ok=True)
            return None
    return pid


def spawn(env: dict, service: str, cmd: list[str], cwd: Path, extra_env: dict) -> None:
    log = open(log_file(env, service), "a")
    log.write(f"\n--- {datetime.now().isoformat(timespec='seconds')} {' '.join(cmd)}\n")
    log.flush()
    proc = subprocess.Popen(
        cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        env={**os.environ, **extra_env}, start_new_session=True,
    )  # fmt: skip
    pid_file(env, service).write_text(f"{proc.pid}\n")


def stop_service(env: dict, service: str) -> bool:
    pid = running_pid(env, service)
    if pid is None:
        return False
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGTERM)
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.2)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, signal.SIGKILL)
    pid_file(env, service).unlink(missing_ok=True)
    return True


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def wait_for(url: str, env: dict, service: str, seconds: int = 60) -> None:
    for _ in range(seconds * 2):
        if http_ok(url):
            return
        if running_pid(env, service) is None:
            break
        time.sleep(0.5)
    tail = "\n".join(log_file(env, service).read_text().splitlines()[-20:])
    raise EnvError(f"The {service} did not come up at {url}. Last log lines:\n{tail}")


# --- install, migrate, start -------------------------------------------------------------------


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(env: dict) -> None:
    root = Path(env["path"])
    print("Syncing backend dependencies (uv)…")
    run(["uv", "sync", "--quiet"], cwd=root / "app" / "backend")
    frontend = root / "app" / "frontend"
    marker = dev_dir(env) / "npm-lock.sha256"
    lock_hash = sha256(frontend / "package-lock.json")
    if not (frontend / "node_modules").exists() or not marker.exists() or marker.read_text() != lock_hash:
        print("Installing frontend dependencies (npm ci)…")
        run(["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"], cwd=frontend)
        marker.write_text(lock_hash)


def migrate(env: dict) -> None:
    backend = Path(env["path"]) / "app" / "backend"
    run(["uv", "run", "--no-sync", "alembic", "upgrade", "head"], cwd=backend)


def bring_up(name: str, env: dict, skip_install: bool = False) -> None:
    root = Path(env["path"])
    if not root.exists():
        raise EnvError(f"The worktree of `{name}` is missing: {root}")
    if not (root / "app" / "backend").exists():
        raise EnvError(f"{root} has no app/ (its branch predates the CEPI app skeleton).")
    ensure_postgres()
    ensure_databases(name)
    if write_env_file(name, env) and running_pid(env, "backend"):
        # The backend reads its settings once at start; hot reload doesn't notice new secrets.
        print("Settings changed; restarting the backend.")
        stop_service(env, "backend")
    if not skip_install:
        install(env)
    print("Running migrations…")
    migrate(env)

    settings = dict(
        line.split("=", 1)
        for line in (dev_dir(env) / "env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    services = {
        "backend": (
            [".venv/bin/uvicorn", "cepi_api.main:app", "--reload",
             "--host", "127.0.0.1", "--port", str(api_port(env))],
            root / "app" / "backend",
            api_port(env),
        ),
        "frontend": (
            ["node_modules/.bin/vite", "--host", "127.0.0.1"],
            root / "app" / "frontend",
            web_port(env),
        ),
    }  # fmt: skip
    for service, (cmd, cwd, port) in services.items():
        if running_pid(env, service):
            continue
        if not port_free(port):
            raise EnvError(f"Port {port} for the {service} of `{name}` is taken by another process.")
        spawn(env, service, cmd, cwd, settings)
    wait_for(f"http://127.0.0.1:{api_port(env)}/api/health", env, "backend")
    wait_for(f"http://127.0.0.1:{web_port(env)}/api/health", env, "frontend")
    print_env(name, env)


def print_env(name: str, env: dict) -> None:
    dev_db, test_db = db_names(name)
    print(
        f"\nEnvironment `{name}` is running.\n"
        f"  Web:       http://localhost:{web_port(env)}\n"
        f"  API:       http://localhost:{api_port(env)}/api/health  (docs: /docs)\n"
        f"  Branch:    {env['branch']}\n"
        f"  Worktree:  {env['path']}\n"
        f"  Databases: {dev_db}, {test_db} on {PG_CONTAINER} (port {PG_PORT})\n"
        f"  Logs:      {dev_dir(env)}/backend.log, frontend.log"
    )


# --- commands ----------------------------------------------------------------------------------


def resolve(name: str | None) -> tuple[str, dict]:
    if name:
        return name, env_by_name(name)
    return env_for_path(current_root())


def cmd_start(args: argparse.Namespace) -> None:
    name, env = resolve(args.name)
    bring_up(name, env, skip_install=args.skip_install)


def cmd_stop(args: argparse.Namespace) -> None:
    name, env = resolve(args.name)
    stopped = [s for s in SERVICES if stop_service(env, s)]
    print(f"Stopped {', '.join(stopped)} of `{name}`." if stopped else f"`{name}` was not running.")


def cmd_create(args: argparse.Namespace) -> None:
    name = args.name
    if not NAME_RE.match(name) or name == MAIN_ENV:
        raise EnvError("Use a name of lowercase letters, digits and hyphens (not `main`).")
    branch = args.branch or f"epic/{name}"
    path = worktrees_dir() / name
    with registry(write=True) as data:
        if name in data["environments"]:
            raise EnvError(f"Environment `{name}` already exists.")
        if path.exists():
            raise EnvError(f"{path} already exists.")
        root = main_root()
        if git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", cwd=root, check=False):
            git("worktree", "add", str(path), branch, cwd=root)
            print(f"Checked out the existing branch {branch} in {path}.")
        else:
            git("worktree", "add", "-b", branch, str(path), args.base, cwd=root)
            print(f"Created branch {branch} from {args.base} in {path}.")
        env = register(data, name, path, branch)
    if args.no_start:
        print(f"Registered `{name}` (slot {env['slot']}); start it with `start {name}`.")
    else:
        bring_up(name, env)


def env_status(env: dict) -> str:
    if not Path(env["path"]).exists():
        return "missing"
    up = [s for s in SERVICES if running_pid(env, s)]
    if not up:
        return "stopped"
    if len(up) < len(SERVICES):
        return f"partial ({', '.join(up)})"
    return "running" if http_ok(f"http://127.0.0.1:{web_port(env)}/api/health") else "unhealthy"


def cmd_list(args: argparse.Namespace) -> None:
    with registry() as data:
        envs = dict(sorted(data["environments"].items(), key=lambda item: item[1]["slot"]))
    rows = [
        {
            "name": name, "status": env_status(env), "branch": env["branch"],
            "web": web_port(env), "api": api_port(env), "database": db_names(name)[0],
            "path": env["path"],
        }
        for name, env in envs.items()
    ]  # fmt: skip
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("No environments yet.")
        return
    cols = ["name", "status", "branch", "web", "api", "database", "path"]
    widths = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
    print("  ".join(c.upper().ljust(widths[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r[c]).ljust(widths[c]) for c in cols))


def cmd_logs(args: argparse.Namespace) -> None:
    name, env = resolve(args.name)
    for service in SERVICES:
        path = log_file(env, service)
        lines = path.read_text().splitlines()[-args.lines :] if path.exists() else ["(no log)"]
        print(f"==> {name} {service} ({path})")
        print("\n".join(lines))


def cmd_delete(args: argparse.Namespace) -> None:
    name = args.name
    if name == MAIN_ENV:
        raise EnvError("The main checkout can't be deleted; use `stop main` instead.")
    env = env_by_name(name)
    path, branch, root = Path(env["path"]), env["branch"], main_root()
    if Path.cwd().resolve().is_relative_to(path):
        raise EnvError(f"Run delete from outside {path}, e.g. from the main checkout.")

    exists = path.exists()
    dirty = git("status", "--porcelain", cwd=path) if exists else ""
    has_branch = bool(git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", cwd=root, check=False))
    merged = has_branch and run(
        ["git", "merge-base", "--is-ancestor", branch, main_branch()], cwd=root, check=False
    ).returncode == 0
    ahead = git("rev-list", "--count", f"{main_branch()}..{branch}", cwd=root) if has_branch else "0"

    print(f"Deleting environment `{name}` will:")
    print(f"  - stop its backend and frontend ({env_status(env)})")
    print(f"  - drop the databases {', '.join(db_names(name))}")
    print(f"  - remove the worktree {path}" + ("" if exists else " (already gone)"))
    if not has_branch:
        print(f"  - (branch {branch} no longer exists)")
    elif merged:
        print(f"  - delete the branch {branch}: it is merged into {main_branch()}")
    elif args.delete_unmerged_branch:
        print(f"  - DELETE the branch {branch}, which has {ahead} commit(s) not on {main_branch()}")
    else:
        print(f"  - KEEP the branch {branch}: {ahead} commit(s) are not on {main_branch()}")
    if dirty:
        print(f"WARNING: the worktree has uncommitted changes:\n{dirty}")
    if not args.yes:
        print("\nDry run; nothing changed. Run again with --yes to do it.")
        return
    if dirty and not args.force:
        raise EnvError("Uncommitted changes would be lost; pass --force to delete anyway.")

    for service in SERVICES:
        stop_service(env, service)
    ensure_postgres()
    drop_databases(name)
    if exists:
        git("worktree", "remove", *(["--force"] if dirty else []), str(path), cwd=root)
    git("worktree", "prune", cwd=root)
    if has_branch and merged:
        git("branch", "-d", branch, cwd=root)
    elif has_branch and args.delete_unmerged_branch:
        git("branch", "-D", branch, cwd=root)
    with registry(write=True) as data:
        data["environments"].pop(name, None)
    print(f"Deleted environment `{name}`.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("start", help="start an environment (default: the current worktree's)")
    p.add_argument("name", nargs="?")
    p.add_argument("--skip-install", action="store_true", help="don't sync dependencies")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("stop", help="stop an environment's processes (default: current)")
    p.add_argument("name", nargs="?")
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("create", help="create a worktree environment and start it")
    p.add_argument("name", help="environment name, usually the epic slug")
    p.add_argument("--branch", help="branch to use or create (default: epic/<name>)")
    p.add_argument("--base", default=main_branch(), help="start point of a new branch")
    p.add_argument("--no-start", action="store_true")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("list", help="list environments and their state")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("logs", help="show the last log lines (default: current)")
    p.add_argument("name", nargs="?")
    p.add_argument("-n", "--lines", type=int, default=40)
    p.set_defaults(func=cmd_logs)

    p = sub.add_parser("delete", help="stop, drop databases, remove worktree (dry run by default)")
    p.add_argument("name")
    p.add_argument("--yes", action="store_true", help="really do it")
    p.add_argument("--force", action="store_true", help="also discard uncommitted changes")
    p.add_argument("--delete-unmerged-branch", action="store_true")
    p.set_defaults(func=cmd_delete)

    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # keep errors after the output they follow
    try:
        args.func(args)
    except EnvError as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
