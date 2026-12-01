#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Catabyte — vigilante de espacio en disco para macOS.

Un solo archivo, solo librería estándar (funciona con el python3 de macOS, 3.9+).

Comandos:
  catabyte.py daemon        Servicio: panel web + muestreo + escaneos + alertas
  catabyte.py status        Estado del disco y categorías
  catabyte.py scan          Escaneo completo ahora (en primer plano)
  catabyte.py top [RUTA]    Qué ocupa más dentro de una ruta
  catabyte.py growth [-H N] Qué creció en las últimas N horas (24 por defecto)
  catabyte.py clean         Candidatos de limpieza (solo muestra comandos, no borra)
  catabyte.py claude        Uso de disco de Claude Code por cuenta y proyecto
  catabyte.py open          Abre el panel en el navegador
  catabyte.py notify-test   Envía una notificación de prueba
  catabyte.py mcp           Servidor MCP (stdio) para usar Catabyte desde Claude Code

Catabyte solo borra lo que marques en «Limpiar» (panel o run_cleanup por MCP); el resto
del tiempo mide, avisa y sugiere comandos.
"""
import argparse
import fnmatch
import json
import os
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VERSION = "1.2.1"
HOME = os.path.expanduser("~")
DATA_DIR = os.environ.get("CATABYTE_HOME", os.path.join(HOME, ".catabyte"))
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DATA_DIR, "catabyte.db")
TREE_PATH = os.path.join(DATA_DIR, "tree.json")
LATEST_PATH = os.path.join(DATA_DIR, "latest.json")
STATUS_PATH = os.path.join(DATA_DIR, "status.json")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
GB = 1000 ** 3
MB = 1000 ** 2
FDA_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"
# Lo lanza Catabyte.app: ella muestra las notificaciones (las toma de /api/pending)
IN_APP = bool(os.environ.get("CATABYTE_APP"))
PENDING = []
# La app arranca el servicio con el PATH mínimo de macOS: sumar donde viven npm, brew, uv…
TOOL_PATH = os.pathsep.join(
    [d for d in ("/opt/homebrew/bin", "/usr/local/bin", HOME + "/.local/bin", HOME + "/.bun/bin",
                 HOME + "/.volta/bin", HOME + "/.cargo/bin", HOME + "/.docker/bin")
     if os.path.isdir(d)] + [os.environ.get("PATH") or "/usr/bin:/bin:/usr/sbin:/sbin"])

# --------------------------------------------------------------------------
# Categorías (el orden define el color en el panel; no reordenar)
# --------------------------------------------------------------------------
CATS = [
    ("claude", "Claude y agentes IA"),
    ("proyectos", "Proyectos"),
    ("deps", "Dependencias y builds"),
    ("caches", "Cachés y SDKs de desarrollo"),
    ("docker", "Docker, VMs y CI"),
    ("media", "Video y media"),
    ("apps", "Apps y sus datos"),
    ("docs", "Documentos, descargas y backups"),
    ("sistema", "Sistema y otros"),
]
CAT_INDEX = {k: i for i, (k, _) in enumerate(CATS)}
CAT_NAME = dict(CATS)

# Rutas exactas relativas a ~  →  categoría
HOME_RULES = {
    # Claude Code y otros agentes
    ".claude": "claude", ".claude-mem": "claude", ".codex": "claude",
    ".gemini": "claude", ".codeium": "claude", ".windsurf": "claude",
    ".kiro": "claude", ".devin": "claude", ".devin-shared": "claude",
    ".engram": "claude", ".cagent": "claude", ".agents": "claude",
    ".orca": "claude", "orca": "claude", "gsd-workspaces": "claude",
    ".impeccable": "claude", ".pencil": "claude", ".google-calendar-mcp": "claude",
    "Library/Application Support/Claude": "claude",
    "Library/Caches/claude-cli-nodejs": "claude",
    "Library/Caches/com.anthropic.claudefordesktop": "claude",
    "Library/Caches/com.anthropic.claudefordesktop.ShipIt": "claude",
    "Library/Logs/Claude": "claude",
    # Cachés y SDKs
    ".npm": "caches", ".bun": "caches", ".yarn": "caches", ".pub-cache": "caches",
    ".cocoapods": "caches", ".gem": "caches", ".cache": "caches",
    ".homebrew": "caches", ".swiftpm": "caches", ".gradle": "caches",
    ".android": "caches", ".expo": "caches", ".dartServer": "caches",
    ".dart-tool": "caches", ".local": "caches", ".matplotlib": "caches",
    ".gsutil": "caches", ".cargo": "caches", ".rustup": "caches",
    ".nvm": "caches", ".pyenv": "caches", ".m2": "caches",
    "Library/Caches": "caches", "Library/Developer": "caches",
    "Library/Android": "caches", "Library/pnpm": "caches",
    "Library/Python": "caches", "Library/org.swift.swiftpm": "caches",
    "Library/Logs": "caches",
    # Docker, VMs, CI
    ".docker": "docker", ".colima": "docker", ".orbstack": "docker", ".lima": "docker",
    "Library/Containers/com.docker.docker": "docker",
    "Library/Group Containers/group.com.docker": "docker",
    "docker-settings-backup": "docker",
    # Media
    "Movies": "media", "Music": "media", "Pictures": "media",
    "DaVinci Resolve Media": "media", ".media": "media", ".heygen": "media",
    ".hyperframes": "media",
    # Apps
    "Library": "apps", "Applications": "apps",
    # Documentos y backups
    "Desktop": "docs", "Documents": "docs", "Downloads": "docs", "Public": "docs",
    ".Trash": "docs",
    "Library/Application Support/MobileSync": "docs",
    "Library/Mobile Documents": "docs", "Library/CloudStorage": "docs",
    # Proyectos
    "dev_projects": "proyectos", "DataGripProjects": "proyectos", "bin": "proyectos",
}
# Patrones (fnmatch) para carpetas directamente dentro de ~
HOME_PATTERNS = [
    (".claude-*", "claude"),
    ("actions-runner-*", "docker"),
    ("*-backup*", "docs"), ("backups-*", "docs"),
]
# Carpetas regenerables: se cuentan como "Dependencias y builds"
DEP_ALWAYS = {"node_modules", ".venv", "venv", "Pods", ".dart_tool", "__pycache__",
              ".next", ".turbo", ".gradle", "DerivedData", ".expo", ".pytest_cache",
              ".mypy_cache", ".ruff_cache", ".parcel-cache", ".nuxt", ".svelte-kit",
              ".terraform", ".tox"}
DEP_IN_PROJECT = {"build", "dist", "target", ".build", "out", "coverage"}

DEFAULT_CONFIG = {
    "port": 7878,
    "tick_seconds": 300,          # cada cuánto se mide el espacio libre
    "scan_hours": 6,              # cada cuánto se hace el escaneo completo
    "warn_free_pct": 15,          # aviso cuando queda menos de este % libre
    "crit_free_pct": 7,           # alerta crítica
    "drop_gb_per_hour": 5,        # "algo se está devorando el disco"
    "growth_gb_per_day": 10,      # una carpeta creció más de esto en 24 h
    "forecast_days": 7,           # aviso si al ritmo actual se llena en menos días
    "cooldown_hours": 6,          # no repetir la misma alerta antes de esto
    "notify_sound": "Basso",
    "min_node_mb": 20,            # detalle mínimo que se guarda en el mapa
    "stale_days": 45,             # proyecto "inactivo" para sugerir borrar deps
    "extra_roots": ["/Applications", "/opt/homebrew", "/usr/local",
                    "/Library/Developer", "/private/tmp/claude-{uid}"],
    "extra_rules": {},            # {"ruta/relativa/a/~": "categoria"}
    "skip": [],                   # rutas absolutas que no se escanean
}


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_config():
    ensure_dirs()
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            user = json.load(f)
        if isinstance(user, dict):
            cfg.update(user)
    except FileNotFoundError:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
    except (ValueError, OSError) as e:
        log("config.json inválido, usando valores por defecto: %s" % e)
    return cfg


def log(msg):
    sys.stderr.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    sys.stderr.flush()


def fmt(n):
    n = float(n)
    sign = "-" if n < 0 else ""
    n = abs(n)
    if n >= GB:
        return "%s%.1f GB" % (sign, n / GB)
    if n >= MB:
        return "%s%.0f MB" % (sign, n / MB)
    if n >= 1000:
        return "%s%.0f KB" % (sign, n / 1000)
    return "%s%d B" % (sign, n)


def short(path):
    if path == HOME:
        return "~"
    if path.startswith(HOME + os.sep):
        return "~" + path[len(HOME):]
    return path


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# --------------------------------------------------------------------------
# Base de datos
# --------------------------------------------------------------------------
def db():
    ensure_dirs()
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS samples(ts REAL PRIMARY KEY, total INTEGER, free INTEGER);
    CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,
        duration REAL, total INTEGER, free INTEGER, scanned INTEGER, files INTEGER,
        denied INTEGER, cats TEXT);
    CREATE TABLE IF NOT EXISTS nodes(scan_id INTEGER, path TEXT, size INTEGER);
    CREATE INDEX IF NOT EXISTS nodes_scan ON nodes(scan_id);
    CREATE TABLE IF NOT EXISTS alerts(ts REAL, key TEXT, level TEXT, title TEXT, body TEXT);
    CREATE INDEX IF NOT EXISTS alerts_key ON alerts(key, ts);
    """)
    return con


def has_fda():
    """Acceso total al disco (mismas rutas que usa Catabyte.app; la TCC.db por usuario ya no existe)."""
    for p in ("/Library/Application Support/com.apple.TCC/TCC.db",
              HOME + "/Library/Safari", HOME + "/Library/Mail"):
        try:
            if os.path.isdir(p):
                os.listdir(p)
            else:
                open(p, "rb").close()
            return True
        except OSError:
            pass
    return False


def disk():
    u = shutil.disk_usage(HOME)
    return {"total": u.total, "free": u.free, "used": u.total - u.free}


# --------------------------------------------------------------------------
# Escáner
# --------------------------------------------------------------------------
class Scanner(object):
    MAX_KIDS = 60
    MAX_DEPTH = 9

    def __init__(self, cfg):
        self.cfg = cfg
        self.min_node = int(cfg["min_node_mb"]) * MB
        self.rules = {}
        for rel, cat in HOME_RULES.items():
            self.rules[os.path.join(HOME, rel)] = cat
        for rel, cat in (cfg.get("extra_rules") or {}).items():
            if cat in CAT_INDEX:
                self.rules[os.path.join(HOME, rel)] = cat
        self.skip = set(cfg.get("skip") or [])
        self.cats = dict((k, 0) for k, _ in CATS)
        self.files = 0
        self.denied = 0
        self.denied_paths = []
        self.seen = set()
        self.progress = ""
        self.dep_dirs = []          # (ruta, tamaño, días inactivo)
        self.sizes = {}             # rutas "want" → tamaño
        self.details = {}           # ruta → (tamaño, mtime más reciente)
        self.want = set(os.path.join(HOME, p) for p in WANT_PATHS)
        self.detail_roots = {}
        for name in self._claude_dirs():
            self.detail_roots[os.path.join(HOME, name)] = 3
        self.now = time.time()

    @staticmethod
    def _claude_dirs():
        try:
            names = os.listdir(HOME)
        except OSError:
            return []
        return sorted(n for n in names if n == ".claude" or n.startswith(".claude-"))

    def _cat_for(self, path, name, cat, parent):
        exact = self.rules.get(path)
        if exact:
            return exact
        if parent == HOME:
            for pat, c in HOME_PATTERNS:
                if fnmatch.fnmatch(name, pat):
                    return c
            return "apps" if name.startswith(".") else "proyectos"
        if cat in ("proyectos", "docker", "docs", "claude", "media"):
            if name in DEP_ALWAYS:
                return "deps"
            if cat == "proyectos" and name in DEP_IN_PROJECT:
                return "deps"
        return cat

    def _walk(self, path, cat, depth, detail, dev):
        total = 0
        kids = []
        small = 0
        small_n = 0
        newest = 0.0
        deps = []
        ci = CAT_INDEX[cat]
        try:
            it = os.scandir(path)
        except OSError:
            self.denied += 1
            if len(self.denied_paths) < 40:
                self.denied_paths.append(short(path))
            return 0, {"n": os.path.basename(path), "s": 0, "c": ci, "x": 1}, 0.0
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                mode = st.st_mode
                node = None
                if stat.S_ISDIR(mode):
                    if st.st_dev != dev or e.path in self.skip:
                        continue
                    if depth == 0:
                        self.progress = short(e.path)
                    ccat = self._cat_for(e.path, e.name, cat, path)
                    cdet = self.detail_roots.get(e.path, detail - 1 if detail > 0 else 0)
                    try:
                        s, node, _nm = self._walk(e.path, ccat, depth + 1, cdet, dev)
                    except RecursionError:
                        continue
                    if ccat == "deps" and cat != "deps":
                        deps.append((e.path, s))
                    elif st.st_mtime > newest:
                        newest = st.st_mtime
                elif stat.S_ISREG(mode):
                    if st.st_nlink > 1:
                        key = (st.st_dev, st.st_ino)
                        if key in self.seen:
                            continue
                        self.seen.add(key)
                    s = st.st_blocks * 512
                    self.cats[cat] += s
                    self.files += 1
                    if st.st_mtime > newest:
                        newest = st.st_mtime
                    if s >= self.min_node:
                        node = {"n": e.name, "s": s, "c": ci, "f": 1}
                else:
                    continue
                total += s
                if node is not None and s >= self.min_node and depth < self.MAX_DEPTH:
                    kids.append(node)
                else:
                    small += s
                    small_n += 1
        if deps:
            days = int((self.now - newest) / 86400) if newest else None
            for p, s in deps:
                if s >= 100 * MB:
                    self.dep_dirs.append((p, s, days))
        if path in self.want:
            self.sizes[path] = total
        if detail > 0 or path in self.detail_roots:
            self.details[path] = (total, newest)
        me = {"n": os.path.basename(path) or path, "s": total, "c": ci}
        if kids:
            kids.sort(key=lambda k: -k["s"])
            if len(kids) > self.MAX_KIDS:
                for k in kids[self.MAX_KIDS:]:
                    small += k["s"]
                    small_n += 1
                kids = kids[:self.MAX_KIDS]
            if small > 0:
                kids.append({"n": "(%d elementos pequeños)" % small_n, "s": small,
                             "c": ci, "o": 1})
            me["k"] = kids
            # color del nodo = categoría que más pesa dentro
            w = {}
            for k in kids:
                w[k["c"]] = w.get(k["c"], 0) + k["s"]
            me["c"] = max(w, key=w.get)
        return total, me, newest

    def roots(self):
        out = [(HOME, None)]
        uid = str(os.getuid()) if hasattr(os, "getuid") else "501"
        for r in self.cfg.get("extra_roots") or []:
            r = r.replace("{uid}", uid)
            if not os.path.isdir(r) or r == HOME or HOME.startswith(r + os.sep):
                continue
            if "claude" in os.path.basename(r):
                cat = "claude"
            elif r.startswith("/Library/Developer") or r in ("/opt/homebrew", "/usr/local"):
                cat = "caches"
            else:
                cat = "apps"
            out.append((r, cat))
        return out

    def run(self):
        t0 = time.time()
        try:
            threading.stack_size(64 * 1024 * 1024)
        except (ValueError, RuntimeError):
            pass
        result = {}

        def work():
            sys.setrecursionlimit(20000)
            top = []
            scanned = 0
            for root, cat in self.roots():
                try:
                    dev = os.stat(root).st_dev
                except OSError:
                    continue
                self.progress = short(root)
                s, node, _ = self._walk(root, cat or "proyectos", 0,
                                        self.detail_roots.get(root, 0), dev)
                if root == HOME:
                    node["n"] = "~ (" + os.path.basename(HOME) + ")"
                    node["c"] = CAT_INDEX["sistema"]  # contenedor neutro en el mapa
                else:
                    node["n"] = root
                node["p"] = root
                scanned += s
                top.append(node)
            result["top"] = top
            result["scanned"] = scanned

        th = threading.Thread(target=work)
        th.start()
        th.join()
        try:
            threading.stack_size(0)
        except (ValueError, RuntimeError):
            pass
        d = disk()
        scanned = result.get("scanned", 0)
        sistema = max(0, d["used"] - scanned)
        self.cats["sistema"] = sistema
        top = sorted(result.get("top", []), key=lambda n: -n["s"])
        top.append({"n": "Sistema y otros (macOS, no escaneado)", "s": sistema,
                    "c": CAT_INDEX["sistema"], "o": 1})
        tree = {"n": "Disco", "s": d["used"], "c": CAT_INDEX["sistema"], "k": top}
        return {
            "ts": t0, "duration": time.time() - t0, "disk": d, "scanned": scanned,
            "files": self.files, "denied": self.denied,
            "denied_paths": self.denied_paths, "cats": self.cats, "tree": tree,
            "candidates": self._candidates(), "claude": self._claude(),
        }

    # ---- candidatos de limpieza ----
    def _candidates(self):
        out = []
        for rel, title, cmd, note in FIXED_CANDIDATES:
            p = os.path.join(HOME, rel)
            s = self.sizes.get(p, 0)
            if s >= 50 * MB:
                out.append({"path": short(p), "size": s, "title": title,
                            "cmd": cmd, "note": note, "kind": "cache"})
        stale = int(self.cfg.get("stale_days", 45))
        for p, s, days in self.dep_dirs:
            if days is not None and days >= stale and not is_plugin(p):
                out.append({
                    "path": short(p), "size": s, "kind": "deps",
                    "title": "%s de proyecto inactivo (%d días)" % (os.path.basename(p), days),
                    "cmd": "rm -rf %s" % shq(p),
                    "note": "Regenerable: se reinstala con el gestor de paquetes del proyecto.",
                })
        # transcripts viejos de Claude Code
        for cdir in sorted(self.detail_roots):
            proj = os.path.join(cdir, "projects")
            old = 0
            n = 0
            for p, (s, newest) in self.details.items():
                if os.path.dirname(p) == proj and newest and \
                        (self.now - newest) > 30 * 86400:
                    old += s
                    n += 1
            if old >= 50 * MB:
                out.append({
                    "path": short(proj), "size": old, "kind": "claude",
                    "title": "Transcripts de Claude Code sin uso en 30+ días (%d proyecto%s)" % (n, "" if n == 1 else "s"),
                    "cmd": "# en %s/settings.json:  \"cleanupPeriodDays\": 30" % short(cdir),
                    "note": "Claude Code borra solo los transcripts más viejos que ese "
                            "período. Perderías poder reanudar esas sesiones.",
                })
        out.sort(key=lambda c: -c["size"])
        return out

    # ---- uso de Claude Code ----
    def _claude(self):
        accounts = []
        for cdir in sorted(self.detail_roots):
            if cdir not in self.details:
                continue
            total, _ = self.details[cdir]
            parts = []
            projects = []
            for p, (s, newest) in self.details.items():
                parent = os.path.dirname(p)
                if parent == cdir:
                    parts.append({"name": os.path.basename(p), "size": s})
                elif parent == os.path.join(cdir, "projects"):
                    projects.append({"name": decode_project(os.path.basename(p)),
                                     "size": s, "last": newest})
            parts.sort(key=lambda x: -x["size"])
            projects.sort(key=lambda x: -x["size"])
            accounts.append({"dir": short(cdir), "size": total, "parts": parts[:12],
                             "projects": projects[:25],
                             "n_projects": len(projects)})
        accounts.sort(key=lambda a: -a["size"])
        return {"accounts": accounts, "total": self.cats.get("claude", 0)}


def shq(s):
    return "'" + s.replace("'", "'\\''") + "'"


def decode_project(name):
    """-Users-ana-dev-projects-api → ~/dev-projects-api (aprox.)"""
    prefix = "-" + HOME.strip("/").replace("/", "-") + "-"
    if name.startswith(prefix):
        return "~/" + name[len(prefix):]
    if name == prefix[:-1]:
        return "~"
    return name


# rutas (relativas a ~) cuyo tamaño exacto queremos aunque sean pequeñas
FIXED_CANDIDATES = [
    ("Library/Developer/Xcode/DerivedData", "Xcode DerivedData",
     "rm -rf ~/Library/Developer/Xcode/DerivedData/*",
     "Builds intermedios; Xcode los regenera al compilar."),
    ("Library/Developer/Xcode/Archives", "Archives de Xcode",
     "open ~/Library/Developer/Xcode/Archives",
     "Revisar a mano: son builds archivados para distribuir."),
    ("Library/Developer/Xcode/iOS DeviceSupport", "iOS DeviceSupport",
     "rm -rf ~/Library/Developer/Xcode/iOS\\ DeviceSupport/*",
     "Símbolos por versión de iOS; se vuelven a bajar al conectar un dispositivo."),
    ("Library/Developer/CoreSimulator", "Simuladores de iOS",
     "xcrun simctl delete unavailable",
     "Borra los simuladores de versiones de iOS que ya no están instaladas."),
    ("Library/Android/sdk/system-images", "Imágenes del emulador Android",
     "open ~/Library/Android/sdk/system-images",
     "Quitar desde el SDK Manager las versiones que no uses."),
    (".android/avd", "Emuladores Android (AVD)",
     "open ~/.android/avd", "Borrar los AVD que no uses desde Android Studio."),
    (".npm/_cacache", "Caché de npm", "npm cache clean --force", "Regenerable."),
    (".bun/install/cache", "Caché de bun", "bun pm cache rm", "Regenerable."),
    (".yarn/berry/cache", "Caché de yarn", "rm -rf ~/.yarn/berry/cache/*", "Regenerable."),
    ("Library/Caches/Yarn", "Caché de yarn (v1)", "rm -rf ~/Library/Caches/Yarn/*",
     "Regenerable."),
    ("Library/pnpm/store", "Store de pnpm", "pnpm store prune",
     "Quita paquetes que ningún proyecto usa."),
    (".pub-cache", "Caché de Dart/Flutter", "dart pub cache clean --force",
     "Regenerable con flutter pub get; también quita lo instalado con dart pub global."),
    (".cocoapods/repos", "Repos de CocoaPods", "open ~/.cocoapods/repos",
     "Revisar: specs de CocoaPods; pod repo update los vuelve a bajar."),
    ("Library/Caches/CocoaPods", "Caché de CocoaPods", "pod cache clean --all",
     "Regenerable."),
    ("Library/Caches/Homebrew", "Descargas de Homebrew", "brew cleanup -s --prune=all",
     "Regenerable."),
    ("Library/Caches/pip", "Caché de pip", "rm -rf ~/Library/Caches/pip/*", "Regenerable."),
    (".cache/uv", "Caché de uv", "uv cache clean", "Regenerable."),
    (".cache/huggingface", "Modelos de Hugging Face", "open ~/.cache/huggingface",
     "Revisar: los modelos se vuelven a descargar si los borras."),
    (".cache/whisper", "Modelos de Whisper", "open ~/.cache/whisper",
     "Se vuelven a descargar al transcribir."),
    (".gradle/caches", "Caché de Gradle", "rm -rf ~/.gradle/caches", "Regenerable."),
    ("Library/Caches/ms-playwright", "Navegadores de Playwright",
     "rm -rf ~/Library/Caches/ms-playwright/*", "Se reinstalan con npx playwright install."),
    ("Library/Caches/Google", "Caché de Chrome y apps de Google",
     "open ~/Library/Caches/Google", "Cerrar Chrome antes de borrar."),
    ("Library/Containers/com.docker.docker", "Docker Desktop (caché de build e imágenes sin nombre)",
     "docker builder prune -f && docker image prune -f",
     "Solo caché de build e imágenes sin nombre; no toca contenedores ni volúmenes. "
     "Docker Desktop tiene que estar abierto. El tamaño es todo Docker: libera menos."),
    (".Trash", "Papelera", "rm -rf ~/.Trash/*", "Definitivo: vacía la Papelera."),
    ("Library/Application Support/MobileSync/Backup", "Backups de iPhone/iPad",
     "open ~/Library/Application\\ Support/MobileSync/Backup",
     "Gestionar desde Finder > iPhone > Gestionar copias."),
    ("Library/Caches/claude-cli-nodejs", "Caché de Claude Code CLI",
     "rm -rf ~/Library/Caches/claude-cli-nodejs", "Logs y caché; regenerable."),
    ("Library/Logs", "Logs de aplicaciones", "open ~/Library/Logs",
     "Revisar cuáles son grandes."),
]
WANT_PATHS = [c[0] for c in FIXED_CANDIDATES]

# --------------------------------------------------------------------------
# Limpieza: el cliente solo manda ids; lo que se ejecuta sale de esta tabla.
# rel → (acción, argumento, marcado por defecto). Lo que no está acá es revisión manual.
#   run: comandos (sin shell) · empty: vacía la carpeta · rmtree: borra la carpeta
# --------------------------------------------------------------------------
CLEAN_ACTIONS = {
    "Library/Developer/Xcode/DerivedData": ("empty", None, True),
    "Library/Developer/Xcode/iOS DeviceSupport": ("empty", None, False),
    "Library/Developer/CoreSimulator": ("run", [["xcrun", "simctl", "delete", "unavailable"]], True),
    ".npm/_cacache": ("run", [["npm", "cache", "clean", "--force"]], True),
    ".bun/install/cache": ("run", [["bun", "pm", "cache", "rm"]], True),
    ".yarn/berry/cache": ("empty", None, True),
    "Library/Caches/Yarn": ("empty", None, True),
    "Library/pnpm/store": ("run", [["pnpm", "store", "prune"]], True),
    ".pub-cache": ("run", [["dart", "pub", "cache", "clean", "--force"]], False),
    "Library/Caches/CocoaPods": ("run", [["pod", "cache", "clean", "--all"]], True),
    "Library/Caches/Homebrew": ("run", [["brew", "cleanup", "-s", "--prune=all"]], True),
    "Library/Caches/pip": ("empty", None, True),
    ".cache/uv": ("run", [["uv", "cache", "clean"]], True),
    ".gradle/caches": ("rmtree", None, True),
    "Library/Caches/ms-playwright": ("empty", None, True),
    "Library/Containers/com.docker.docker": (
        "run", [["docker", "builder", "prune", "-f"], ["docker", "image", "prune", "-f"]], True),
    ".Trash": ("empty", None, False),
    "Library/Caches/claude-cli-nodejs": ("rmtree", None, True),
}
CLEAN_LOG = os.path.join(DATA_DIR, "limpieza.log")


def is_plugin(p):
    """node_modules de plugins de Claude Code (~/.claude*/plugins/…): no se reinstalan solos."""
    parts = p[len(HOME) + 1:].split(os.sep) if p.startswith(HOME + os.sep) else []
    return len(parts) > 1 and parts[0].startswith(".claude") and parts[1] == "plugins"


def dep_ok(p):
    """Se puede borrar: carpeta de dependencias real, dentro de ~, sin enlaces en la ruta."""
    name = os.path.basename(p)
    return (p.startswith(HOME + os.sep) and os.path.realpath(p) == p and os.path.isdir(p)
            and (name in DEP_ALWAYS or name in DEP_IN_PROJECT) and not is_plugin(p))


DOCKER_SOCKS = [HOME + "/.docker/run/docker.sock", "/var/run/docker.sock"]


def docker_up():
    """El daemon de Docker de ESTA Mac responde (Docker Desktop abierto)."""
    for path in DOCKER_SOCKS:
        try:
            with closing(socket.socket(socket.AF_UNIX)) as k:
                k.settimeout(1)
                k.connect(path)
                return True
        except OSError:
            pass
    return False


def clean_action(c):
    """Qué se haría con un candidato: dict con kind/arg/path/default, o {"why": motivo}."""
    p = os.path.expanduser(c.get("path", ""))
    if c.get("kind") == "deps":
        if not dep_ok(p):
            return {"why": "ya no está o no es una carpeta de dependencias"}
        return {"kind": "rmtree", "arg": None, "path": p,
                "default": os.path.basename(p) in DEP_ALWAYS}
    spec = CLEAN_ACTIONS.get(p[len(HOME) + 1:]) if p.startswith(HOME + os.sep) else None
    if not spec:
        return {"why": "revisión manual"}
    kind, arg, default = spec
    if not os.path.isdir(p) or os.path.islink(p):
        return {"why": "la carpeta ya no está"}
    for argv in arg or []:
        if not shutil.which(argv[0], path=TOOL_PATH):
            return {"why": "no encontré %s" % argv[0]}
        if argv[0] == "docker" and not docker_up():
            return {"why": "Docker no está abierto"}
    return {"kind": kind, "arg": arg, "path": p, "default": default}


FIXED_BY_PATH = dict((os.path.join(HOME, r), (t, cmd, note)) for r, t, cmd, note in FIXED_CANDIDATES)


def load_candidates():
    """Candidatos del último escaneo con los textos de FIXED_CANDIDATES actuales: lo que se
    muestra para confirmar tiene que ser lo que se ejecuta, aunque el escaneo sea viejo."""
    out = []
    for c in (read_json(LATEST_PATH) or {}).get("candidates", []):
        t = FIXED_BY_PATH.get(os.path.expanduser(c.get("path", "")))
        out.append(dict(c, title=t[0], cmd=t[1], note=t[2]) if t else c)
    return out


def clean_plan():
    out = []
    for c in load_candidates():
        a = clean_action(c)
        out.append({"id": c["path"], "title": c["title"], "path": c["path"], "size": c["size"],
                    "cmd": c["cmd"], "note": c["note"], "ok": "why" not in a,
                    "why": a.get("why"), "default": bool(a.get("default"))})
    return out


# Explorador: lo que el usuario marca a mano. Nada fuera de ~, y estas zonas nunca.
PROTECT_TREE = {  # ni la carpeta ni nada adentro
    ".ssh": "claves SSH", ".gnupg": "claves GPG", ".catabyte": "los datos de Catabyte",
    "Library/Keychains": "los llaveros de macOS",
    "Library/Mobile Documents": "iCloud Drive: borrar acá lo borra en todos tus dispositivos",
    "Library/CloudStorage": "una carpeta sincronizada: borrar acá lo borra en la nube",
    "Library/Mail": "la base de datos de Mail", "Library/Messages": "la base de Mensajes",
    "Pictures/Photos Library.photoslibrary": "la fototeca: se administra desde la app Fotos",
    "Library/Application Support/com.apple.TCC": "los permisos de macOS",
}
PROTECT_SELF = [  # la carpeta en sí no; lo de adentro sí
    "Library", "Library/Application Support", "Library/Containers", "Library/Group Containers",
    "Library/Preferences", "Library/Caches", "Library/Developer", "Library/Logs", "Desktop",
    "Documents", "Downloads", "Pictures", "Movies", "Music", "Public", "Applications",
    "dev_projects", ".Trash", ".config", ".local", ".cache",
]


def deletable(p):
    """None si el usuario puede borrar p desde el explorador; si no, el motivo."""
    if not isinstance(p, str):
        return "ruta inválida"
    p = os.path.normpath(os.path.expanduser(p))
    if not p.startswith(HOME + os.sep):
        return "está fuera de tu carpeta personal"
    parent = os.path.dirname(p)
    if os.path.realpath(parent) != parent:
        return "la ruta pasa por un enlace"
    if not os.path.lexists(p):
        return "ya no existe"
    rel = p[len(HOME) + 1:]
    for t, why in PROTECT_TREE.items():
        if rel == t or rel.startswith(t + "/"):
            return "protegido: " + why
        if t.startswith(rel + "/"):
            return "contiene " + why
    if any(rel == s or s.startswith(rel + "/") for s in PROTECT_SELF) or \
            ("/" not in rel and rel.startswith(".claude")):  # config y sesiones de Claude Code
        return "carpeta base: se puede borrar lo que tiene adentro"
    return None


def remove_path(p, mode):
    """Borra p o lo mueve a la Papelera (mode "trash"). Devuelve la lista de errores."""
    trash = os.path.join(HOME, ".Trash")
    if mode == "trash" and not p.startswith(trash + os.sep):
        name = os.path.basename(p)
        dest, n = os.path.join(trash, name), 2
        root, ext = os.path.splitext(name)
        while os.path.lexists(dest):  # nunca pisar algo que ya está en la Papelera
            dest, n = os.path.join(trash, "%s %d%s" % (root, n, ext)), n + 1
        try:
            os.rename(p, dest)
            return []
        except OSError as e:
            return ["%s: %s" % (short(p), e)]
    errs = []
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p, onerror=lambda _f, path, exc: errs.append("%s: %s" % (short(path), exc[1])))
    else:
        try:
            os.unlink(p)
        except OSError as e:
            errs.append("%s: %s" % (short(p), e))
    return errs


def run_clean_action(a, mode="delete"):
    """Ejecuta una acción de CLEAN_ACTIONS / deps. Devuelve (ok, salida)."""
    if a["kind"] == "run":
        out = []
        env = dict(os.environ, PATH=TOOL_PATH)
        for argv in a["arg"]:
            exe = shutil.which(argv[0], path=TOOL_PATH)
            try:
                r = subprocess.run([exe] + argv[1:], env=env, cwd=HOME, timeout=900,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
            except (OSError, subprocess.SubprocessError) as e:
                return False, "".join(out) + str(e)
            out.append(r.stdout.decode("utf-8", "replace"))
            if r.returncode != 0:
                return False, "".join(out)
        return True, "".join(out)
    p = a["path"]
    try:
        targets = [p] if a["kind"] == "rmtree" else [e.path for e in os.scandir(p)]
    except OSError as e:
        return False, str(e)
    errs = []
    for t in targets:
        errs += remove_path(t, mode)  # vaciar la Papelera (~/.Trash) siempre es definitivo
    return not errs, "\n".join(errs[:5])


# --------------------------------------------------------------------------
# Guardado de escaneos y crecimiento
# --------------------------------------------------------------------------
def flatten(node, path, out, depth=0, min_size=100 * MB):
    for k in node.get("k", []):
        if k.get("o"):
            continue
        p = k.get("p") or (os.path.join(path, k["n"]) if path else k["n"])
        if k["s"] >= min_size:
            out.append((p, k["s"]))
            if depth < 8:
                flatten(k, p, out, depth + 1, min_size)


def save_scan(res):
    rows = []
    flatten(res["tree"], "", rows)
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO scans(ts,duration,total,free,scanned,files,denied,cats)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (res["ts"], res["duration"], res["disk"]["total"], res["disk"]["free"],
             res["scanned"], res["files"], res["denied"], json.dumps(res["cats"])))
        sid = cur.lastrowid
        con.executemany("INSERT INTO nodes VALUES(?,?,?)",
                        [(sid, p, s) for p, s in rows])
        cutoff = time.time() - 45 * 86400
        con.execute("DELETE FROM nodes WHERE scan_id IN (SELECT id FROM scans WHERE ts<?)",
                    (cutoff,))
        con.execute("DELETE FROM scans WHERE ts<?", (cutoff,))
        con.execute("DELETE FROM samples WHERE ts<?", (time.time() - 90 * 86400,))
        con.commit()
    write_json(TREE_PATH, res["tree"])
    meta = dict((k, res[k]) for k in ("ts", "duration", "disk", "scanned", "files",
                                      "denied", "denied_paths", "cats", "candidates",
                                      "claude"))
    meta["scan_id"] = sid
    write_json(LATEST_PATH, meta)
    return sid


def growth(hours=24.0, base_scan=None):
    """Compara el último escaneo con uno de hace ~hours horas."""
    with closing(db()) as con:
        last = con.execute("SELECT id,ts,cats FROM scans ORDER BY ts DESC LIMIT 1").fetchone()
        if not last:
            return None
        if base_scan is None:
            target = last[1] - hours * 3600
            base = con.execute(
                "SELECT id,ts,cats FROM scans WHERE id<>? ORDER BY ABS(ts-?) LIMIT 1",
                (last[0], target)).fetchone()
        else:
            base = con.execute("SELECT id,ts,cats FROM scans WHERE id=?",
                               (base_scan,)).fetchone()
        if not base:
            return {"from": None, "to": last[1], "items": [], "cats": {}}
        a = dict(con.execute("SELECT path,size FROM nodes WHERE scan_id=?", (base[0],)))
        b = dict(con.execute("SELECT path,size FROM nodes WHERE scan_id=?", (last[0],)))
    deltas = {}
    for p in set(a) | set(b):
        d = b.get(p, 0) - a.get(p, 0)
        # un nodo ausente estaba bajo el umbral (100 MB): delta aproximado
        if abs(d) >= 50 * MB:
            deltas[p] = d
    # quedarse con los culpables más profundos: se descarta el padre si sus
    # hijos explican ≥60 % de su cambio
    explained = {}
    for p, d in deltas.items():
        par = os.path.dirname(p)
        if par in deltas and deltas[par] * d > 0:
            explained[par] = explained.get(par, 0) + abs(d)
    items = []
    for p, d in deltas.items():
        if explained.get(p, 0) >= 0.6 * abs(d):
            continue
        items.append({"path": short(p), "delta": d, "size": b.get(p, 0)})
    items.sort(key=lambda x: -abs(x["delta"]))
    ca, cb = json.loads(base[2]), json.loads(last[2])
    cats = dict((k, cb.get(k, 0) - ca.get(k, 0)) for k, _ in CATS)
    return {"from": base[1], "to": last[1], "items": items[:40], "cats": cats}


def forecast():
    """Días hasta llenarse según la tendencia de los últimos 3 días."""
    now = time.time()
    with closing(db()) as con:
        rows = con.execute("SELECT ts,free FROM samples WHERE ts>? ORDER BY ts",
                           (now - 3 * 86400,)).fetchall()
    if len(rows) < 6 or rows[-1][0] - rows[0][0] < 6 * 3600:
        return None
    n = len(rows)
    mx = sum(r[0] for r in rows) / n
    my = sum(r[1] for r in rows) / n
    den = sum((r[0] - mx) ** 2 for r in rows)
    if den == 0:
        return None
    slope = sum((r[0] - mx) * (r[1] - my) for r in rows) / den  # bytes/seg
    per_day = slope * 86400
    out = {"per_day": per_day, "days": None}
    if per_day < -100 * MB:
        out["days"] = rows[-1][1] / -per_day
    return out


# --------------------------------------------------------------------------
# Notificaciones y alertas
# --------------------------------------------------------------------------
def notify(title, body, cfg=None, critical=False):
    log("NOTIFICACIÓN: %s — %s" % (title, body))
    if IN_APP:
        PENDING.append({"ts": time.time(), "title": title, "body": body,
                        "critical": critical})
        del PENDING[:-50]
        return True
    if sys.platform != "darwin":
        return False

    def esc(s):
        return s.replace("\\", "\\\\").replace('"', '\\"')
    script = 'display notification "%s" with title "Catabyte" subtitle "%s"' % (
        esc(body), esc(title))
    sound = (cfg or {}).get("notify_sound")
    if sound:
        script += ' sound name "%s"' % esc("Sosumi" if critical else sound)
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script], timeout=15,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (OSError, subprocess.SubprocessError) as e:
        log("no se pudo notificar: %s" % e)
        return False


def alert(cfg, key, level, title, body, cooldown_h=None):
    """Registra y notifica, respetando el enfriamiento por clave."""
    cd = (cooldown_h if cooldown_h is not None else cfg["cooldown_hours"]) * 3600
    now = time.time()
    with closing(db()) as con:
        last = con.execute("SELECT MAX(ts) FROM alerts WHERE key=?", (key,)).fetchone()[0]
        if last and now - last < cd:
            return False
        con.execute("INSERT INTO alerts VALUES(?,?,?,?,?)", (now, key, level, title, body))
        con.commit()
    notify(title, body, cfg, critical=(level == "crit"))
    return True


def level_for(cfg, d):
    pct = 100.0 * d["free"] / d["total"] if d["total"] else 100
    if pct < cfg["crit_free_pct"]:
        return "crit"
    if pct < cfg["warn_free_pct"]:
        return "warn"
    return "ok"


def recent_alerts(n=30):
    with closing(db()) as con:
        rows = con.execute("SELECT ts,key,level,title,body FROM alerts ORDER BY ts DESC"
                           " LIMIT ?", (n,)).fetchall()
    return [dict(zip(("ts", "key", "level", "title", "body"), r)) for r in rows]


# --------------------------------------------------------------------------
# Servicio
# --------------------------------------------------------------------------
class Daemon(object):
    def __init__(self, cfg):
        self.cfg = cfg
        self.scanner = None
        self.scan_lock = threading.Lock()
        self.scan_started = None
        self.last_error = None
        self.clean = {}
        self.clean_lock = threading.Lock()

    # ---- limpieza ----
    def start_clean(self, ids, paths=(), mode="delete"):
        """ids: sugerencias aprobadas; paths: rutas marcadas en el explorador."""
        if mode not in ("trash", "delete"):
            return {"started": False, "error": "modo inválido"}
        if not self.clean_lock.acquire(False):
            return {"started": False, "error": "Ya hay una limpieza en curso."}
        cands = dict((c["path"], c) for c in load_candidates())
        jobs, rejected, covered = [], [], []
        for i in ids:
            why = clean_action(cands[i]).get("why") if i in cands else "no es una sugerencia"
            if why:
                rejected.append({"id": i, "why": why})
            else:
                jobs.append(({"id": i, "title": cands[i]["title"], "state": "pending"}, cands[i]))
                covered.append(os.path.expanduser(i))
        paths = sorted(set(os.path.normpath(os.path.expanduser(p)) for p in paths
                           if isinstance(p, str)), key=len)
        for p in paths:
            if any(p == c or p.startswith(c + os.sep) for c in covered):
                continue  # ya lo cubre otra cosa marcada (una carpeta padre o una sugerencia)
            why = deletable(p)
            if why:
                rejected.append({"id": short(p), "why": why})
            else:
                jobs.append(({"id": short(p), "title": short(p), "state": "pending"},
                             {"path": p, "kind": "path"}))
                covered.append(p)
        if not jobs:
            self.clean_lock.release()
            return {"started": False, "error": "Nada de lo elegido se puede limpiar.",
                    "rejected": rejected}
        self.clean = {"running": True, "ts": time.time(), "free_before": disk()["free"],
                      "mode": mode, "items": [j[0] for j in jobs], "rejected": rejected}
        threading.Thread(target=self._clean, args=(jobs, mode), daemon=True).start()
        return {"started": True, "rejected": rejected}

    def _clean(self, jobs, mode="delete"):
        st = self.clean
        try:
            for it, cand in jobs:
                it["state"] = "running"
                # se valida de nuevo justo antes de borrar
                if cand.get("kind") == "path":
                    why = deletable(cand["path"])
                    a = {"why": why} if why else {"kind": "path", "path": cand["path"]}
                else:
                    a = clean_action(cand)
                before = disk()["free"]
                if "why" in a:
                    ok, out = False, a["why"]
                elif a["kind"] == "path":
                    errs = remove_path(a["path"], mode)
                    ok, out = not errs, "\n".join(errs[:5])
                else:
                    ok, out = run_clean_action(a, mode)
                it["freed"] = disk()["free"] - before
                it["state"] = "ok" if ok else "error"
                it["msg"] = out.strip()[-300:]
                try:
                    with open(CLEAN_LOG, "a", encoding="utf-8") as f:
                        f.write("[%s] %s — %s — %s — %s — liberó %s\n%s\n" % (
                            time.strftime("%Y-%m-%d %H:%M:%S"), it["title"],
                            cand.get("cmd") or cand["path"],
                            "Papelera" if mode == "trash" else "definitivo",
                            "ok" if ok else "ERROR", fmt(it["freed"]), out.strip()[-2000:]))
                except OSError:
                    pass
        finally:
            time.sleep(2)  # APFS libera el espacio con un poco de retraso
            st["free_after"] = disk()["free"]
            st["running"] = False
            self.clean_lock.release()
        freed = st["free_after"] - st["free_before"]
        errs = sum(1 for it, _ in jobs if it["state"] == "error")
        body = "Se liberaron %s; quedan %s libres." % (fmt(max(0, freed)), fmt(st["free_after"]))
        if mode == "trash":
            body += " Lo movido a la Papelera libera espacio cuando la vacíes."
        notify("Limpieza terminada", body + (" %d con error (ver el panel)." % errs if errs else ""),
               self.cfg)
        log("limpieza: %d elementos, liberó %s, %d errores" % (len(jobs), fmt(freed), errs))
        self.start_scan()

    # ---- escaneo ----
    def scanning(self):
        return self.scanner is not None

    def start_scan(self, explain=False):
        if not self.scan_lock.acquire(False):
            return False
        t = threading.Thread(target=self._scan, args=(explain,), daemon=True)
        t.start()
        return True

    def _scan(self, explain):
        try:
            prev = None
            with closing(db()) as con:
                r = con.execute("SELECT id FROM scans ORDER BY ts DESC LIMIT 1").fetchone()
                prev = r[0] if r else None
            self.scan_started = time.time()
            self.scanner = Scanner(self.cfg)
            res = self.scanner.run()
            save_scan(res)
            log("escaneo listo: %s en %d archivos, %.0f s, %d carpetas sin permiso" % (
                fmt(res["scanned"]), res["files"], res["duration"], res["denied"]))
            self._post_scan(prev, explain)
        except Exception as e:  # noqa
            self.last_error = str(e)
            log("error en escaneo: %r" % e)
        finally:
            self.scanner = None
            self.scan_lock.release()
            self.write_status()

    def _post_scan(self, prev, explain):
        cfg = self.cfg
        if explain and prev:
            g = growth(base_scan=prev)
            ups = [i for i in (g or {}).get("items", []) if i["delta"] > 0][:3]
            if ups:
                body = "; ".join("%s +%s" % (i["path"], fmt(i["delta"])) for i in ups)
                alert(cfg, "culprit", "warn", "Esto es lo que está creciendo", body,
                      cooldown_h=0.5)
        g = growth(24)
        if g and g.get("from") and (g["to"] - g["from"]) <= 36 * 3600:
            lim = cfg["growth_gb_per_day"] * GB
            for i in g["items"]:
                if i["delta"] >= lim:
                    alert(cfg, "grow:" + i["path"], "warn",
                          "Una carpeta está creciendo rápido",
                          "%s creció %s en ~24 h (ahora %s)" % (
                              i["path"], fmt(i["delta"]), fmt(i["size"])),
                          cooldown_h=24)

    # ---- muestreo ----
    def tick(self):
        cfg = self.cfg
        d = disk()
        now = time.time()
        with closing(db()) as con:
            con.execute("INSERT OR REPLACE INTO samples VALUES(?,?,?)",
                        (now, d["total"], d["free"]))
            con.commit()
            old = con.execute(
                "SELECT ts,free FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts LIMIT 1",
                (now - 3900, now - 600)).fetchone()
            last_scan = con.execute("SELECT MAX(ts) FROM scans").fetchone()[0]
        lvl = level_for(cfg, d)
        pct = 100.0 * d["free"] / d["total"]
        if lvl == "crit":
            alert(cfg, "free:crit", "crit", "Disco casi lleno",
                  "Quedan %s libres (%.0f %%). Abre el panel: http://127.0.0.1:%d" % (
                      fmt(d["free"]), pct, cfg["port"]), cooldown_h=1)
        elif lvl == "warn":
            alert(cfg, "free:warn", "warn", "Poco espacio en disco",
                  "Quedan %s libres (%.0f %%)." % (fmt(d["free"]), pct))
        if old:
            hours = max((now - old[0]) / 3600.0, 1e-6)
            dropped = old[1] - d["free"]
            if dropped / hours >= cfg["drop_gb_per_hour"] * GB and dropped >= 1 * GB:
                fired = alert(cfg, "drop", "warn", "Algo se está devorando el disco",
                              "Bajó %s en %d min. Buscando al culpable…" % (
                                  fmt(dropped), int(hours * 60)), cooldown_h=1)
                if fired and (not last_scan or now - last_scan > 900):
                    self.start_scan(explain=True)
        fc = forecast()
        if fc and fc.get("days") is not None and fc["days"] < cfg["forecast_days"]:
            alert(cfg, "forecast", "warn", "El disco se llenará pronto",
                  "Al ritmo actual (%s/día) se llena en ~%.1f días." % (
                      fmt(-fc["per_day"]), fc["days"]), cooldown_h=24)
        if not last_scan or now - last_scan > cfg["scan_hours"] * 3600:
            self.start_scan()
        self.write_status()

    def loop(self):
        while True:
            try:
                self.cfg.update(load_config())
                self.tick()
            except Exception as e:  # noqa
                log("error en tick: %r" % e)
            time.sleep(max(30, int(self.cfg["tick_seconds"])))

    # ---- estado ----
    def status(self):
        st = build_status(self.cfg)
        st["scanning"] = self.scanning()
        if self.scanner is not None:
            st["progress"] = {"files": self.scanner.files, "at": self.scanner.progress,
                              "elapsed": time.time() - (self.scan_started or time.time())}
        st["error"] = self.last_error
        return st

    def write_status(self):
        try:
            st = self.status()
            write_json(STATUS_PATH, {
                "ts": time.time(), "free": st["disk"]["free"],
                "total": st["disk"]["total"], "level": st["level"],
                "port": self.cfg["port"], "scanning": st["scanning"]})
        except Exception as e:  # noqa
            log("no se pudo escribir status.json: %r" % e)


def build_status(cfg):
    d = disk()
    latest = read_json(LATEST_PATH) or {}
    cats = dict(latest.get("cats") or {})
    if cats:
        scanned = sum(v for k, v in cats.items() if k != "sistema")
        cats["sistema"] = max(0, d["used"] - scanned)
    g = growth(24) if latest else None
    return {
        "version": VERSION, "now": time.time(), "disk": d,
        "level": level_for(cfg, d), "host": os.uname().nodename if hasattr(os, "uname") else "",
        "cats": [{"key": k, "name": n, "size": cats.get(k, 0),
                  "delta": (g or {}).get("cats", {}).get(k)} for k, n in CATS],
        "scan": dict((k, latest.get(k)) for k in ("ts", "duration", "files", "denied",
                                                  "denied_paths", "scan_id", "scanned")),
        "forecast": forecast(),
        "alerts": recent_alerts(20),
        "config": dict((k, cfg[k]) for k in (
            "warn_free_pct", "crit_free_pct", "drop_gb_per_hour", "growth_gb_per_day",
            "forecast_days", "scan_hours", "tick_seconds")),
        "config_path": short(CONFIG_PATH),
        "fda": has_fda(),
        "scanning": False,
    }


def history(hours):
    now = time.time()
    with closing(db()) as con:
        rows = con.execute("SELECT ts,free FROM samples WHERE ts>? ORDER BY ts",
                           (now - hours * 3600,)).fetchall()
    step = max(1, len(rows) // 600)
    if step > 1:
        last = rows[-1]
        rows = rows[::step]
        if rows[-1] != last:
            rows.append(last)
    return [[r[0], r[1]] for r in rows]


def make_handler(daemon):
    class H(BaseHTTPRequestHandler):
        server_version = "Catabyte/" + VERSION

        def log_message(self, *a):
            pass

        def _ok_host(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self._ok_host():
                return self._send(403, {"error": "host"})
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html"):
                    with open(os.path.join(APP_DIR, "dashboard.html"), "rb") as f:
                        return self._send(200, f.read(), "text/html; charset=utf-8")
                if u.path == "/api/status":
                    return self._send(200, daemon.status())
                if u.path == "/api/tree":
                    try:
                        with open(TREE_PATH, "rb") as f:
                            return self._send(200, f.read())
                    except OSError:
                        return self._send(200, {})
                if u.path == "/api/history":
                    h = float(q.get("hours", ["168"])[0])
                    return self._send(200, history(min(h, 24 * 90)))
                if u.path == "/api/growth":
                    h = float(q.get("hours", ["24"])[0])
                    return self._send(200, growth(h) or {"items": [], "cats": {}})
                if u.path == "/api/latest":
                    latest = read_json(LATEST_PATH) or {}
                    return self._send(200, {"candidates": load_candidates(),
                                            "claude": latest.get("claude", {})})
                if u.path == "/api/clean/plan":
                    return self._send(200, clean_plan())
                if u.path == "/api/clean":
                    return self._send(200, daemon.clean)
                if u.path == "/api/clean/rules":
                    return self._send(200, {"home": HOME, "tree": PROTECT_TREE,
                                            "self": PROTECT_SELF})
                if u.path == "/api/pending":
                    since = float(q.get("since", ["0"])[0])
                    return self._send(200, [p for p in PENDING if p["ts"] > since])
                return self._send(404, {"error": "no existe"})
            except Exception as e:  # noqa
                return self._send(500, {"error": str(e)})

        def do_POST(self):
            if not self._ok_host() or self.headers.get("X-Catabyte") != "1":
                return self._send(403, {"error": "prohibido"})
            if self.path == "/api/scan":
                return self._send(200, {"started": daemon.start_scan()})
            if self.path == "/api/notify-test":
                ok = notify("Prueba de Catabyte", "Así se verán las alertas de disco.",
                            daemon.cfg)
                return self._send(200, {"sent": ok})
            if self.path == "/api/permisos":
                subprocess.run(["open", FDA_URL])
                return self._send(200, {"opened": True})
            if self.path == "/api/clean":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(min(n, 200000)) or b"{}")
                    ids, paths = body.get("ids", []), body.get("paths", [])
                    mode = body.get("mode", "delete")
                except (ValueError, AttributeError):
                    ids = None
                lists_ok = all(isinstance(x, list) and all(isinstance(i, str) for i in x)
                               for x in (ids, paths)) if ids is not None else False
                if not lists_ok:
                    return self._send(400, {"error": "se esperaba {\"ids\": [..], \"paths\": [..], "
                                                     "\"mode\": \"trash\"|\"delete\"}"})
                return self._send(200, daemon.start_clean(ids, paths, mode))
            return self._send(404, {"error": "no existe"})
    return H


def run_daemon(cfg, no_loop=False):
    try:
        os.nice(10)
    except (OSError, AttributeError):
        pass
    d = Daemon(cfg)
    srv = ThreadingHTTPServer(("127.0.0.1", int(cfg["port"])), make_handler(d))
    srv.daemon_threads = True
    log("Catabyte %s en http://127.0.0.1:%d  (datos en %s)" % (VERSION, cfg["port"], DATA_DIR))
    if IN_APP:
        def watch_parent():
            # si Catabyte.app muere sin cerrarnos, no dejar el puerto ocupado
            while os.getppid() != 1:
                time.sleep(5)
            log("Catabyte.app se cerró; termino el servicio")
            os._exit(0)
        threading.Thread(target=watch_parent, daemon=True).start()
    if not no_loop:
        threading.Thread(target=d.loop, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


# --------------------------------------------------------------------------
# Textos (CLI y MCP)
# --------------------------------------------------------------------------
def text_status(cfg):
    st = build_status(cfg)
    d = st["disk"]
    names = {"ok": "OK", "warn": "ATENCIÓN", "crit": "CRÍTICO"}
    lines = ["Disco: %s libres de %s (%.0f %% libre) — %s" % (
        fmt(d["free"]), fmt(d["total"]), 100.0 * d["free"] / d["total"],
        names[st["level"]])]
    fc = st["forecast"]
    if fc and fc.get("days") is not None:
        lines.append("Tendencia: %s/día → se llena en ~%.1f días" % (
            fmt(-fc["per_day"]), fc["days"]))
    elif fc:
        lines.append("Tendencia: %s%s/día" % ("+" if fc["per_day"] > 0 else "",
                                              fmt(fc["per_day"])))
    if st["scan"].get("ts"):
        lines.append("Último escaneo: %s (%d archivos, %d carpetas sin permiso)" % (
            time.strftime("%Y-%m-%d %H:%M", time.localtime(st["scan"]["ts"])),
            st["scan"]["files"] or 0, st["scan"]["denied"] or 0))
        lines.append("")
        for c in sorted(st["cats"], key=lambda c: -c["size"]):
            dl = ""
            if c["delta"] and abs(c["delta"]) >= 50 * MB:
                dl = "   (%s%s en 24 h)" % ("+" if c["delta"] > 0 else "", fmt(c["delta"]))
            lines.append("  %-34s %10s%s" % (c["name"], fmt(c["size"]), dl))
    else:
        lines.append("Aún no hay escaneo. Corre: catabyte.py scan")
    return "\n".join(lines)


def find_node(tree, path):
    """Busca una ruta absoluta en el árbol guardado."""
    path = os.path.abspath(os.path.expanduser(path))
    for root in tree.get("k", []):
        rp = root.get("p")
        if not rp:
            continue
        if path == rp:
            return root, rp
        if path.startswith(rp.rstrip("/") + "/"):
            node = root
            for part in path[len(rp.rstrip("/")) + 1:].split("/"):
                nxt = None
                for k in node.get("k", []):
                    if k["n"] == part:
                        nxt = k
                        break
                if nxt is None:
                    return None, None
                node = nxt
            return node, path
    return None, None


def text_top(path=None, n=20):
    tree = read_json(TREE_PATH)
    if not tree:
        return "Aún no hay escaneo. Corre: catabyte.py scan"
    if path:
        node, p = find_node(tree, path)
        if node is None:
            return ("No hay detalle guardado para %s (pesa menos del mínimo del mapa "
                    "o no se escaneó)." % path)
        title = "%s — %s" % (short(p), fmt(node["s"]))
    else:
        node, title = tree, "Disco — %s usados" % fmt(tree["s"])
    lines = [title]
    for k in sorted(node.get("k", []), key=lambda k: -k["s"])[:n]:
        tag = "" if k.get("f") or k.get("o") else "/"
        lines.append("  %10s  %-28s %s%s" % (fmt(k["s"]), "[" + CATS[k["c"]][1][:26] + "]",
                                               k["n"], tag))
    if not node.get("k"):
        lines.append("  (sin más detalle por debajo de este nivel)")
    return "\n".join(lines)


def text_growth(hours=24):
    g = growth(hours)
    if not g or not g.get("from"):
        return "Hace falta al menos dos escaneos para comparar."
    span = (g["to"] - g["from"]) / 3600.0
    lines = ["Cambios entre %s y %s (%.1f h):" % (
        time.strftime("%d/%m %H:%M", time.localtime(g["from"])),
        time.strftime("%d/%m %H:%M", time.localtime(g["to"])), span)]
    if not g["items"]:
        lines.append("  Nada cambió más de 50 MB.")
    for i in g["items"][:25]:
        lines.append("  %s%10s  %s  (ahora %s)" % (
            "+" if i["delta"] > 0 else "", fmt(i["delta"]), i["path"], fmt(i["size"])))
    return "\n".join(lines)


def text_clean():
    latest = read_json(LATEST_PATH)
    if not latest:
        return "Aún no hay escaneo. Corre: catabyte.py scan"
    cands = clean_plan()
    if not cands:
        return "No encontré candidatos de limpieza de más de 50 MB."
    total = sum(c["size"] for c in cands)
    lines = ["Candidatos de limpieza (%s en total). Los marcados [limpiable] se pueden borrar "
             "con el botón Limpiar del panel o run_cleanup (id = la ruta):" % fmt(total), ""]
    for c in cands:
        tag = "[limpiable%s]" % ("" if c["default"] else ", opcional") if c["ok"] \
            else "[%s]" % c["why"]
        lines.append("%10s  %s  %s  —  %s" % (fmt(c["size"]), tag, c["title"], c["path"]))
        lines.append("            $ %s" % c["cmd"])
        lines.append("            %s" % c["note"])
    return "\n".join(lines)


def text_run_cleanup(cfg, ids, confirm, paths=(), mode="trash"):
    plan = dict((c["id"], c) for c in clean_plan())
    sel = [plan[i] for i in ids if i in plan and plan[i]["ok"]]
    bad = ["%s (%s)" % (i, plan[i]["why"] if i in plan else "no es una sugerencia")
           for i in ids if i not in plan or not plan[i]["ok"]]
    pth = [p for p in paths if deletable(p) is None]
    bad += ["%s (%s)" % (p, deletable(p)) for p in paths if deletable(p) is not None]
    lines = ["No se pueden limpiar (se ignoran): " + "; ".join(bad)] if bad else []
    if not sel and not pth:
        return "\n".join(lines + ["Nada que limpiar. Usá cleanup_candidates para ver los ids."])
    if mode not in ("trash", "delete"):
        return "mode tiene que ser \"trash\" o \"delete\"."
    if not confirm:
        lines.append("Se %s:" % ("movería a la Papelera" if mode == "trash" else "borraría para siempre"))
        lines += ["  %10s  %s  $ %s" % (fmt(c["size"]), c["title"], c["cmd"]) for c in sel]
        lines += ["  %10s  %s" % ("", short(os.path.expanduser(p))) for p in pth]
        lines.append("Pedile confirmación al usuario y repetí con confirm=true.")
        return "\n".join(lines)
    r = daemon_post(cfg, "/api/clean", {"ids": [c["id"] for c in sel], "paths": pth, "mode": mode})
    if not r.get("started"):
        return "\n".join(lines + ["No se inició: %s" % r.get("error")])
    t0 = time.time()
    st = {}
    while time.time() - t0 < 600:
        time.sleep(2)
        st = daemon_get(cfg, "/api/clean")
        if not st.get("running"):
            break
    for it in st.get("items", []):
        lines.append("  %-8s %s%s" % (it["state"], it["title"],
                                      " — liberó %s" % fmt(it["freed"]) if "freed" in it else ""))
        if it["state"] == "error" and it.get("msg"):
            lines.append("           " + it["msg"].splitlines()[-1])
    if st.get("running"):
        lines.append("Sigue corriendo; el progreso está en el panel.")
    else:
        lines.append("Liberado: %s. Libre ahora: %s. Catabyte vuelve a escanear." % (
            fmt(st["free_after"] - st["free_before"]), fmt(st["free_after"])))
    return "\n".join(lines)


def text_claude():
    latest = read_json(LATEST_PATH)
    if not latest:
        return "Aún no hay escaneo. Corre: catabyte.py scan"
    cl = latest.get("claude", {})
    lines = ["Claude y agentes IA en total: %s" % fmt(cl.get("total", 0)), ""]
    for a in cl.get("accounts", []):
        lines.append("%s — %s (%d proyectos con sesiones)" % (
            a["dir"], fmt(a["size"]), a["n_projects"]))
        for p in a["parts"][:6]:
            lines.append("    %10s  %s/" % (fmt(p["size"]), p["name"]))
        if a["projects"]:
            lines.append("  Proyectos con más transcripts:")
        for p in a["projects"][:8]:
            when = time.strftime("%d/%m/%Y", time.localtime(p["last"])) if p["last"] else "?"
            lines.append("    %10s  %s  (último uso %s)" % (fmt(p["size"]), p["name"], when))
        lines.append("")
    return "\n".join(lines)


def scan_foreground(cfg):
    sc = Scanner(cfg)
    done = threading.Event()

    def prog():
        while not done.wait(2):
            sys.stderr.write("\r  %d archivos… %s\033[K" % (sc.files, sc.progress[:50]))
            sys.stderr.flush()
    if sys.stderr.isatty():
        threading.Thread(target=prog, daemon=True).start()
    res = sc.run()
    done.set()
    sys.stderr.write("\r\033[K")
    save_scan(res)
    return res


def daemon_post(cfg, path, body=None):
    import urllib.request
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (cfg["port"], path),
                                 data=json.dumps(body).encode() if body else b"",
                                 headers={"X-Catabyte": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


def daemon_get(cfg, path):
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (cfg["port"], path), timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


# --------------------------------------------------------------------------
# Servidor MCP (stdio) para Claude Code
# --------------------------------------------------------------------------
MCP_TOOLS = [
    ("disk_status", "Estado del disco de la Mac: espacio libre, nivel de alerta, "
     "tendencia y uso por categoría (Claude, proyectos, dependencias, cachés, Docker…).",
     {}),
    ("top_consumers", "Lista lo que más ocupa dentro de una ruta (según el último "
     "escaneo). Sin ruta, muestra el nivel superior del disco.",
     {"path": {"type": "string", "description": "Ruta absoluta o con ~ (opcional)"},
      "limit": {"type": "integer", "description": "Cuántos elementos (20 por defecto)"}}),
    ("growth", "Qué carpetas crecieron o se redujeron en las últimas N horas.",
     {"hours": {"type": "number", "description": "Ventana en horas (24 por defecto)"}}),
    ("cleanup_candidates", "Candidatos de limpieza con su tamaño, el comando y si se pueden "
     "borrar con run_cleanup (cachés, node_modules de proyectos inactivos, DerivedData, Docker…). "
     "No borra nada.", {}),
    ("run_cleanup", "Limpia lo que el usuario aprobó: sugerencias (ids de cleanup_candidates) "
     "y/o rutas dentro de ~ (las zonas protegidas se rechazan). Sin confirm solo muestra qué "
     "haría: pedile confirmación al usuario antes de confirm=true. Por defecto mueve a la Papelera.",
     {"ids": {"type": "array", "items": {"type": "string"},
              "description": "Sugerencias tal como las lista cleanup_candidates"},
      "paths": {"type": "array", "items": {"type": "string"},
                "description": "Carpetas o archivos dentro de ~ que el usuario eligió"},
      "mode": {"type": "string", "enum": ["trash", "delete"],
               "description": "trash (recuperable, por defecto) o delete (definitivo)"},
      "confirm": {"type": "boolean", "description": "true para ejecutar de verdad"}}),
    ("claude_code_usage", "Espacio que ocupan las cuentas de Claude Code (~/.claude*), "
     "por carpeta y por proyecto.", {}),
    ("scan_now", "Lanza un escaneo completo del disco ahora (tarda unos minutos).", {}),
    ("recent_alerts", "Alertas de disco recientes emitidas por Catabyte.", {}),
]


def mcp_call(cfg, name, args):
    if name == "disk_status":
        return text_status(cfg)
    if name == "top_consumers":
        return text_top(args.get("path") or None, int(args.get("limit") or 20))
    if name == "growth":
        return text_growth(float(args.get("hours") or 24))
    if name == "cleanup_candidates":
        return text_clean()
    if name == "run_cleanup":
        return text_run_cleanup(cfg, list(args.get("ids") or []), args.get("confirm") is True,
                                list(args.get("paths") or []), args.get("mode") or "trash")
    if name == "claude_code_usage":
        return text_claude()
    if name == "recent_alerts":
        al = recent_alerts(15)
        if not al:
            return "Sin alertas registradas."
        return "\n".join("%s  [%s] %s — %s" % (
            time.strftime("%d/%m %H:%M", time.localtime(a["ts"])), a["level"],
            a["title"], a["body"]) for a in al)
    if name == "scan_now":
        try:
            r = daemon_post(cfg, "/api/scan")
            return ("Escaneo iniciado en el servicio." if r.get("started")
                    else "Ya hay un escaneo en curso.")
        except Exception:
            res = scan_foreground(cfg)
            return "Escaneo completo: %s en %d archivos (%.0f s)." % (
                fmt(res["scanned"]), res["files"], res["duration"])
    raise ValueError("herramienta desconocida: %s" % name)


def run_mcp(cfg):
    out = sys.stdout

    def send(obj):
        out.write(json.dumps(obj, ensure_ascii=False) + "\n")
        out.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        if mid is None:
            continue  # notificación
        try:
            if method == "initialize":
                pv = (msg.get("params") or {}).get("protocolVersion") or "2024-11-05"
                res = {"protocolVersion": pv, "capabilities": {"tools": {}},
                       "serverInfo": {"name": "catabyte", "version": VERSION}}
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": [{"name": n, "description": d, "inputSchema": {
                    "type": "object", "properties": p}} for n, d, p in MCP_TOOLS]}
            elif method == "tools/call":
                p = msg.get("params") or {}
                try:
                    text = mcp_call(cfg, p.get("name"), p.get("arguments") or {})
                    res = {"content": [{"type": "text", "text": text}]}
                except Exception as e:  # noqa
                    res = {"content": [{"type": "text", "text": "Error: %s" % e}],
                           "isError": True}
            else:
                send({"jsonrpc": "2.0", "id": mid,
                      "error": {"code": -32601, "message": "método no soportado"}})
                continue
            send({"jsonrpc": "2.0", "id": mid, "result": res})
        except Exception as e:  # noqa
            send({"jsonrpc": "2.0", "id": mid,
                  "error": {"code": -32603, "message": str(e)}})


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(prog="catabyte", description="Vigilante de disco")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("daemon").add_argument("--no-loop", action="store_true")
    sub.add_parser("status")
    sub.add_parser("scan")
    t = sub.add_parser("top")
    t.add_argument("path", nargs="?")
    t.add_argument("-n", type=int, default=20)
    g = sub.add_parser("growth")
    g.add_argument("-H", "--hours", type=float, default=24)
    for c in ("clean", "claude", "open", "notify-test", "mcp"):
        sub.add_parser(c)
    a = ap.parse_args()
    cfg = load_config()
    if a.cmd == "daemon":
        return run_daemon(cfg, a.no_loop)
    if a.cmd == "scan":
        res = scan_foreground(cfg)
        print("Escaneado: %s en %d archivos (%.0f s). %d carpetas sin permiso." % (
            fmt(res["scanned"]), res["files"], res["duration"], res["denied"]))
        print(text_status(cfg))
        return 0
    if a.cmd == "top":
        print(text_top(a.path, a.n))
    elif a.cmd == "growth":
        print(text_growth(a.hours))
    elif a.cmd == "clean":
        print(text_clean())
    elif a.cmd == "claude":
        print(text_claude())
    elif a.cmd == "open":
        subprocess.run(["open", "http://127.0.0.1:%d" % cfg["port"]])
    elif a.cmd == "notify-test":
        ok = notify("Prueba de Catabyte", "Así se verán las alertas de disco.", cfg)
        print("Enviada." if ok else "No se pudo enviar (¿no es macOS?).")
    elif a.cmd == "mcp":
        run_mcp(cfg)
    else:
        print(text_status(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
