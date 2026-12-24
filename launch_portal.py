"""
KnowUrAttendance - fast launcher
================================

Called by start_portal.bat. It does the same job the old .bat did, but only does the
slow parts when they are actually needed:

  * pip install      -> only if requirements.txt changed or a package is missing
  * npm ci           -> when frontend dependencies are missing or the lockfile changed
  * npm run build    -> whenever the source hash differs from the last successful build
  * NEVER silently serve an old frontend bundle after a source change
  * browser          -> opens Google Chrome directly the moment the server answers
                        (no PowerShell, no fixed delay, falls back to the default browser)
  * daily DB backup  -> one safe copy per day in ./backups (keeps the last 14)

Nothing here changes the app itself. Ctrl+C in this window still stops the server.

Optional environment variables:
  PORTAL_PORT   port to use (default 8000)
  PORTAL_HOST   127.0.0.1 = this computer only (default)
                0.0.0.0 = reachable from phones on the same Wi-Fi
"""

import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DIST_INDEX = FRONTEND / "dist" / "index.html"

PORT = int(os.environ.get("PORTAL_PORT", "8000"))
HOST = os.environ.get("PORTAL_HOST", "127.0.0.1")
URL = f"http://localhost:{PORT}"
BACKUP_KEEP = 30

# import name for each package in requirements.txt
REQUIRED_MODULES = ["fastapi", "uvicorn", "pydantic", "jwt", "multipart", "dotenv", "openpyxl"]


def say(msg=""):
    print(msg, flush=True)


def load_local_environment():
    """Load backend/.env once before launcher checks and before the FastAPI app starts.

    The FastAPI modules also load this file, but loading it here makes launcher diagnostics
    and child-process configuration agree with the actual backend configuration.
    """
    env_files = [ROOT / ".env", BACKEND / ".env"]
    existing = [p for p in env_files if p.exists()]
    if not existing:
        return False
    try:
        from dotenv import load_dotenv
        for env_file in existing:
            load_dotenv(env_file, override=True)
        return True
    except Exception as exc:
        say(f"[WARNING] Could not load backend/.env: {exc}")
        return False


def persistent_database_path():
    """Return the database path that survives replacing/extracting a new ZIP."""
    configured = os.environ.get("ATTENDANCE_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "KnowUrAttendance" / "attendance.db"


def prepare_database_path():
    """Keep live data outside the extracted application folder.

    The bundled DB is used only once, when no persistent DB exists yet. After that,
    extracting a newer ZIP cannot roll the user's live attendance backwards.
    """
    target = persistent_database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    bundled = BACKEND / "attendance.db"
    if not target.exists() and bundled.exists():
        src = sqlite3.connect(str(bundled), timeout=5)
        dst = sqlite3.connect(str(target), timeout=5)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        say(f"[data] Initialized persistent database from bundled data: {target}")
    os.environ["ATTENDANCE_DB_PATH"] = str(target)
    os.environ.setdefault("JWT_SECRET_FILE", str(target.parent / ".jwt_secret"))
    return target


# ----------------------------------------------------------------------------
# 1. Python dependencies
# ----------------------------------------------------------------------------
def missing_modules():
    return [m for m in REQUIRED_MODULES if importlib.util.find_spec(m) is None]


def ensure_python_deps():
    req = BACKEND / "requirements.txt"
    stamp = BACKEND / ".requirements.installed"
    try:
        same = stamp.exists() and stamp.read_bytes() == req.read_bytes()
    except OSError:
        same = False

    if not missing_modules() and (same or not stamp.exists()):
        # Everything importable. First run with no stamp: just record it, no pip needed.
        if not same:
            try:
                shutil.copyfile(req, stamp)
            except OSError:
                pass
        return True

    say("[setup] Installing backend dependencies (first run or requirements changed)...")
    result = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(req)])
    if result.returncode == 0:
        try:
            shutil.copyfile(req, stamp)
        except OSError:
            pass
        return True

    if missing_modules():
        say("[ERROR] Could not install: " + ", ".join(missing_modules()))
        say("        Check your internet connection and run start_portal.bat again.")
        return False
    say("[WARNING] pip had an issue but all packages are present - continuing.")
    return True


# ----------------------------------------------------------------------------
# 2. Frontend build (only when needed)
# ----------------------------------------------------------------------------
def newest_mtime(paths):
    latest = 0.0
    for p in paths:
        p = Path(p)
        if p.is_file():
            latest = max(latest, p.stat().st_mtime)
        elif p.is_dir():
            for dirpath, _dirs, files in os.walk(p):
                for name in files:
                    try:
                        latest = max(latest, os.stat(os.path.join(dirpath, name)).st_mtime)
                    except OSError:
                        pass
    return latest


def frontend_source_hash():
    """Hash the actual frontend inputs, not filesystem mtimes.

    ZIP extraction and copying projects can give files identical timestamps, which made the
    old mtime-only check capable of serving an older dist bundle.
    """
    h = hashlib.sha256()
    roots = [FRONTEND / "src", FRONTEND / "public"]
    files = []
    for root in roots:
        if root.exists():
            files.extend(p for p in root.rglob("*") if p.is_file())
    files.extend(
        p for p in (FRONTEND / "index.html", FRONTEND / "package.json", FRONTEND / "package-lock.json", FRONTEND / "vite.config.js")
        if p.exists()
    )
    for path in sorted(files):
        rel = path.relative_to(FRONTEND).as_posix().encode()
        h.update(rel + b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def frontend_is_stale():
    if not DIST_INDEX.exists():
        return True
    stamp = FRONTEND / "dist" / ".source-hash"
    if not stamp.exists():
        return True
    try:
        return stamp.read_text(encoding="utf-8").strip() != frontend_source_hash()
    except OSError:
        return True


def node_modules_stale():
    marker = FRONTEND / "node_modules" / ".package-lock.json"
    if not marker.exists():
        return True
    m = marker.stat().st_mtime
    for name in ("package.json", "package-lock.json"):
        f = FRONTEND / name
        if f.exists() and f.stat().st_mtime > m:
            return True
    return False


def ensure_frontend():
    """Build the frontend from source and never silently serve an old bundle.

    A missing/stale bundle is a deployment error. Falling back to an older dist is dangerous
    because users can see old UI code while the backend contains newer APIs.
    """
    if not frontend_is_stale():
        say("[frontend] Existing bundle matches current source.")
        return True

    if not shutil.which("npm"):
        say("[ERROR] Frontend source has changed (or has never been built), but npm was not found.")
        say("        Install Node.js LTS, then run start_portal.bat again.")
        return False

    package_lock = FRONTEND / "package-lock.json"
    if not package_lock.exists():
        say("[ERROR] frontend/package-lock.json is missing. Cannot perform a reproducible frontend install.")
        return False

    if node_modules_stale():
        say("[setup] Installing exact frontend dependencies with npm ci...")
        r = subprocess.run("npm ci --no-audit --no-fund", shell=True, cwd=str(FRONTEND))
        if r.returncode != 0:
            say("[ERROR] npm ci failed. The portal will NOT start with an old frontend bundle.")
            say("        Fix Node/npm/network access and run start_portal.bat again.")
            return False

    say("[setup] Building frontend from the current source with Vite...")
    r = subprocess.run("npm run build", shell=True, cwd=str(FRONTEND))
    if r.returncode != 0:
        say("[ERROR] npm run build failed. The portal will NOT start with an old frontend bundle.")
        return False

    # Only write the stamp after a successful build. This makes stale bundles impossible to
    # mistake for current source. Vite has already replaced dist contents at this point.
    try:
        (FRONTEND / "dist" / ".source-hash").write_text(frontend_source_hash(), encoding="utf-8")
    except OSError as exc:
        say(f"[ERROR] Frontend built, but its source stamp could not be written: {exc}")
        return False

    say("[frontend] Build completed successfully. Current source is now being served.")
    return True


# ----------------------------------------------------------------------------
# 3. Daily database backup (safe while the DB is in WAL mode)
# ----------------------------------------------------------------------------
def daily_backup():
    try:
        env_path = os.environ.get("ATTENDANCE_DB_PATH")
        db = Path(env_path) if env_path else BACKEND / "attendance.db"
        if not db.exists():
            return
        # Keep automatic backups beside the persistent database. On Render this means
        # /data/backups, not the ephemeral application container filesystem.
        folder = db.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"attendance_{datetime.date.today():%Y-%m-%d}.db"
        if target.exists():
            return
        src = sqlite3.connect(str(db), timeout=5)
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        for old in sorted(folder.glob("attendance_*.db"))[:-BACKUP_KEEP]:
            old.unlink()
        say(f"[backup] Saved today's database backup -> backups\\{target.name}")
    except Exception as exc:  # a backup problem must never stop the portal
        say(f"[WARNING] Daily backup skipped: {exc}")


# ----------------------------------------------------------------------------
# 4. Browser + networking helpers
# ----------------------------------------------------------------------------
def port_open(port, timeout=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def portal_already_running():
    try:
        with urllib.request.urlopen(URL + "/openapi.json", timeout=2) as resp:
            title = json.load(resp).get("info", {}).get("title", "")
            return "KnowUrAttendance" in title
    except Exception:
        return False


def find_chrome():
    candidates = []
    if os.name == "nt":
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(
                        root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
                    ) as key:
                        candidates.append(Path(winreg.QueryValue(key, None)))
                except OSError:
                    pass
        except ImportError:
            pass
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    for name in ("chrome", "google-chrome", "chromium"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def open_in_browser():
    chrome = find_chrome()
    if chrome:
        try:
            flags = 0
            if os.name == "nt":
                flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            subprocess.Popen([chrome, URL], creationflags=flags, close_fds=True)
            return
        except OSError:
            pass
    import webbrowser
    say("[INFO] Chrome not found - opening your default browser instead.")
    webbrowser.open(URL)


def open_when_ready(started_at):
    # Poll the port every 0.2s. uvicorn only starts listening after the app has fully
    # loaded, so an open port means the site will load - no more "site can't be reached".
    for _ in range(300):
        if port_open(PORT):
            say(f"[OK] Portal is up in {time.time() - started_at:.1f}s - opening Chrome...")
            open_in_browser()
            return
        time.sleep(0.2)


def backend_source_hash():
    """Same algorithm as backend/app/main.py:_backend_fingerprint (hash of backend/app/*.py)."""
    h = hashlib.sha256()
    for path in sorted((BACKEND / "app").glob("*.py")):
        h.update(path.name.encode() + b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def running_build_info():
    """Ask the server already on our port which build it loaded (None if it can't say)."""
    try:
        with urllib.request.urlopen(URL + "/api/build-info", timeout=3) as resp:
            return json.load(resp)
    except Exception:
        return None


def listening_pids(port):
    pids = set()
    try:
        if os.name == "nt":
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[3].upper() == "LISTENING" and parts[1].endswith(f":{port}"):
                    pids.add(int(parts[4]))
        else:
            tried = False
            if shutil.which("lsof"):
                tried = True
                out = subprocess.run(["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
                pids.update(int(x) for x in out.split() if x.strip().isdigit())
            if not pids and shutil.which("ss"):
                import re
                out = subprocess.run(["ss", "-ltnpH", f"sport = :{port}"], capture_output=True, text=True).stdout
                pids.update(int(x) for x in re.findall(r"pid=(\d+)", out))
            if not pids and os.path.isdir("/proc"):
                # Last resort on Linux without lsof/ss: map the listening socket inode to a PID.
                inodes = set()
                for table in ("/proc/net/tcp", "/proc/net/tcp6"):
                    try:
                        for line in open(table).read().splitlines()[1:]:
                            f = line.split()
                            if f[3] == "0A" and int(f[1].rsplit(":", 1)[1], 16) == port:
                                inodes.add(f[9])
                    except OSError:
                        pass
                wanted = {f"socket:[{i}]" for i in inodes}
                for pid_dir in os.listdir("/proc"):
                    if not pid_dir.isdigit():
                        continue
                    fd_dir = f"/proc/{pid_dir}/fd"
                    try:
                        for fd in os.listdir(fd_dir):
                            if os.readlink(f"{fd_dir}/{fd}") in wanted:
                                pids.add(int(pid_dir))
                    except OSError:
                        pass
    except Exception:
        pass
    pids.discard(os.getpid())
    return pids


def stop_running_portal(port):
    """Stop an OLD KnowUrAttendance server so the new code can start. True when the port is free."""
    for pid in listening_pids(port):
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
            else:
                os.kill(pid, 15)
        except Exception:
            pass
    for _ in range(50):
        if not port_open(port):
            return True
        time.sleep(0.2)
    return not port_open(port)


def lan_addresses():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the active adapter
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


def jwt_configured():
    if os.environ.get("JWT_SECRET_KEY", "").strip():
        return True
    env_file = BACKEND / ".env"
    if env_file.exists():
        for line in env_file.read_text(errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("JWT_SECRET_KEY=") and line.split("=", 1)[1].strip():
                return True
    return False


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def main():
    started = time.time()

    # Make sure this launcher sits inside the real project folder.
    missing = [n for n, ok in (
        ("backend\\app\\main.py", (BACKEND / "app" / "main.py").is_file()),
        ("frontend\\package.json", (FRONTEND / "package.json").is_file()),
    ) if not ok]
    if missing:
        say("[ERROR] This launcher is not inside your full project folder.")
        say("        Missing: " + ", ".join(missing))
        say(f"        It is running from: {ROOT}")
        say("        Copy start_portal.bat, launch_portal.py, create_desktop_shortcut.bat,")
        say("        portal.ico and .gitignore INTO your original know-ur-attendance folder")
        say("        (the one that contains the 'backend' and 'frontend' folders), and")
        say("        backend\\requirements.txt into its 'backend' folder.")
        return 1

    # Resolve Python dependencies and local configuration before using PORT/HOST.
    # This fixes the old ordering bug where backend/.env was loaded after PORT/HOST
    # had already been read, making PORTAL_PORT/PORTAL_HOST ineffective.
    if not ensure_python_deps():
        return 1

    env_loaded = load_local_environment()
    global PORT, HOST, URL
    PORT = int(os.environ.get("PORTAL_PORT", "8000"))
    HOST = os.environ.get("PORTAL_HOST", "127.0.0.1")
    URL = f"http://localhost:{PORT}"

    if env_loaded:
        smtp_ok = bool(os.environ.get("SMTP_EMAIL", "").strip() and os.environ.get("SMTP_APP_PASSWORD", "").strip())
        cr_ok = bool(
            os.environ.get("BOOTSTRAP_CR_USERNAME", "").strip()
            and os.environ.get("BOOTSTRAP_CR_PASSWORD", "").strip()
            and os.environ.get("BOOTSTRAP_CR_EMAIL", "").strip()
        )
        say(f"[config] backend/.env loaded | Main CR bootstrap: {'configured' if cr_ok else 'missing'} | SMTP: {'configured' if smtp_ok else 'missing'}")
    else:
        say("[config] backend/.env not found. Local SMTP/bootstrap credentials are not loaded.")
        say("         Copy backend/.env.example to backend/.env and fill the required values.")
        say("         On Render, set the same variables in the service Environment settings.")

    # Something already answers on our port.
    if port_open(PORT):
        if not portal_already_running():
            say(f"[ERROR] Port {PORT} is being used by another program.")
            say("        Close it, or set PORTAL_PORT to a different number, then try again.")
            return 1
        info = running_build_info()
        if info and info.get("backend") == backend_source_hash():
            # Same backend code is live. Still make sure the frontend bundle matches the
            # source (it is read from disk on every request, so a rebuild is picked up).
            load_local_environment()
            if frontend_is_stale() and not ensure_frontend():
                return 1
            say(f"[INFO] Portal is already running the CURRENT code on port {PORT} - opening Chrome.")
            open_in_browser()
            return 0
        say("[UPDATE] An OLDER copy of the portal is still running on this port.")
        say("         Restarting it so the updated code is actually used...")
        if not stop_running_portal(PORT):
            say("[ERROR] Could not stop the old portal automatically.")
            say("        Close the old 'KnowUrAttendance' window (or end python.exe in Task Manager)")
            say("        and run start_portal.bat again.")
            return 1
        say("[UPDATE] Old portal stopped.")

    if not ensure_frontend():
        return 1
    db_path = prepare_database_path()
    daily_backup()

    if not jwt_configured():
        say("[NOTICE] JWT_SECRET_KEY is not set in backend\\.env - login tokens use the default key")
        say("         from the source code. See the launcher notes to set one (takes 1 minute).")

    say()
    try:
        fe = (FRONTEND / "dist" / ".source-hash").read_text(encoding="utf-8").strip()[:10]
    except OSError:
        fe = "unknown"
    say(f"[build] backend {backend_source_hash()[:10]} | frontend {fe}  (shown in the portal footer too)")
    say(f"[INFO] Persistent database file: {db_path}")
    if HOST == "0.0.0.0":
        ips = lan_addresses()
        if ips:
            say("[INFO] Phones on the SAME Wi-Fi can open the portal at:")
            for ip in ips:
                say(f"         http://{ip}:{PORT}")
        say("       (First time only: allow Python through the Windows Firewall, tick Private + Public.)")
    else:
        say("[INFO] Local-only mode: this computer only.")
    say("[INFO] Press Ctrl+C in this window to stop the server.")
    say("=" * 70)
    say()

    threading.Thread(target=open_when_ready, args=(started,), daemon=True).start()

    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    os.environ["PYTHONPATH"] = "."
    import uvicorn
    try:
        uvicorn.run("app.main:app", host=HOST, port=PORT)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
