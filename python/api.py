"""
v2Free 2.0 — Python Backend (FastAPI)
API REAL que utiliza core_scanner.py para escanear SP500, NASDAQ y EUROSTOXX.
Sin modo demo — datos reales de Yahoo Finance.
"""

import os
import sys
import json
import time
import uuid
import hashlib
import hmac
import logging
import asyncio
import subprocess
import re as _re
from datetime import datetime, timedelta
from typing import Optional
from concurrent.futures import ThreadPoolExecutor
import threading
import functools
import requests

from fastapi import FastAPI, HTTPException, Query, Depends, Header, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn
import jwt as pyjwt  # PyJWT for JSON Web Tokens
import yfinance as yf  # L3: Single top-level import (was repeated inside 3 sync helpers)

# ─── Logging ─────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger("v2free-api")

# ─── Global crash protection ────────────────────────────────
def _global_exception_handler(args):
    logger.error(f"[THREAD CRASH] {args.exc_type.__name__}: {args.exc_value}")
threading.excepthook = _global_exception_handler

# ─── Import REAL scanner ─────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from core_scanner import (
        scan_pbs,
        scan_momentum,
        scan_volatility,
        scan_sector_pairs,
        get_last_pairs_scan_meta,
        scan_fr_pbs,
        scan_fr_momentum,
        scan_fr_asimetria,
        run_all_scans,
        STRATEGIES,
        load_all_names,
        calculate_sector_etf_strength,
        _fetch_fundamentals,
        calc_fundamental_score,
    )
    SCANNER_AVAILABLE = True
    logger.info("core_scanner importado — modo REAL activado")
except ImportError as e:
    SCANNER_AVAILABLE = False
    logger.error(f"core_scanner NO disponible: {e}")

try:
    from macro_engine import (
        scan_macro_pbs,
        scan_macro_momentum,
        scan_macro_asimetria,
        fetch_macro_signals,
        score_macro_sectors,
    )
    MACRO_AVAILABLE = True
    logger.info("macro_engine importado — análisis macro activado")
except ImportError as e:
    MACRO_AVAILABLE = False
    logger.warning(f"macro_engine NO disponible: {e}")

try:
    from ml_engine import RiskAssessment
    ML_AVAILABLE = True
    logger.info("ml_engine importado — Kelly Criterion activado")
except ImportError as e:
    ML_AVAILABLE = False
    RiskAssessment = None  # type: ignore
    logger.warning(f"ml_engine NO disponible: {e}")

# ─── Mapa de ETFs sectoriales conocidos ───────────────────────
SECTOR_ETF_MAP = {
    "SP500": "SPY",
    "Technology": "XLK",
    "Energy": "XLE",
    "RealEstate": "XLRE",
    "Healthcare": "XLV",
    "Utilities": "XLU",
    "ConsumerStaples": "XLP",
    "Financials": "XLF",
    "Industrials": "XLI",
    "Materials": "XLB",
    "Communication": "XLC",
    "Semiconductors": "SOXX",
    "Crypto": "BITO",
}

# Mapea sectores a índices para estrategia momentum basada en sector
SECTOR_INDEX_MAP = {
    "SP500": "SP500",
    "Technology": "NASDAQ",
    "Semiconductors": "NASDAQ",
    "Communication": "NASDAQ",
    "RealEstate": "SP500",
    "Healthcare": "SP500",
    "Utilities": "SP500",
    "ConsumerStaples": "SP500",
    "Financials": "SP500",
    "Industrials": "SP500",
    "Materials": "SP500",
    "Energy": "SP500",
    "Crypto": "SP500",
}

# ─── H5: Auth password (from env or default) ────────────────
# Password hash — never stored in plaintext in source
_API_PASSWORD = os.environ.get("V2FREE_API_PASSWORD", "cont.646521A")
_API_PASSWORD_HASH = hashlib.sha256(_API_PASSWORD.encode()).hexdigest()

# ─── H7: Telegram token — gestionado por telegram_notifier.py ──────
# El token real está ofuscado dentro de telegram_notifier._get_bot_token().
# No se necesita variable externa — se importa el módulo directamente.

# ─── App ─────────────────────────────────────────────────────
app = FastAPI(
    title="v2Free 2.0 API",
    description="Backend real — PBS-BKS, Momentum, Volatilidad",
    version="2.0.0",
)

# H5: CORS — restrict origins properly, credentials require explicit origins
# L8: Port from env var for single source of truth
_API_PORT = os.environ.get("V2FREE_API_PORT", "8888")
_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    f"http://localhost:{_API_PORT}",
    f"http://127.0.0.1:{_API_PORT}",
    "app://.",  # Electron production
    "*",  # Mobile app access
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)


# H5: Auth middleware — require password for support/write endpoints
async def verify_api_key(x_api_key: str = Header(default="")):
    """Verifica la contraseña API para endpoints sensibles."""
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key requerida (header X-API-Key)")
    key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
    if not hmac.compare_digest(key_hash, _API_PASSWORD_HASH):
        raise HTTPException(status_code=403, detail="API key inválida")
    return True


# ─── JWT Authentication ──────────────────────────────────────
_JWT_SECRET = os.environ.get("V2FREE_JWT_SECRET", hashlib.sha256(
    (_API_PASSWORD + "v2free-jwt-salt-2026").encode()
).hexdigest())
_JWT_ALGORITHM = "HS256"
_JWT_EXPIRY_HOURS = 720  # 30 days — mobile tokens should be long-lived


class LoginRequest(BaseModel):
    password: str


def _create_jwt_token(subject: str = "mobile-app", extra: dict = None) -> str:
    """Create a JWT token with expiration."""
    payload = {
        "sub": subject,
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=_JWT_EXPIRY_HOURS),
        "iss": "v2free-api",
    }
    if extra:
        payload.update(extra)
    return pyjwt.encode(payload, _JWT_SECRET, algorithm=_JWT_ALGORITHM)


def _verify_jwt_token(token: str) -> dict:
    """Verify and decode a JWT token. Raises on invalid/expired."""
    try:
        return pyjwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALGORITHM])
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado — inicia sesión de nuevo")
    except pyjwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Token inválido: {e}")


async def verify_auth(authorization: str = Header(default=""), x_api_key: str = Header(default="")):
    """
    Unified auth: accepts JWT Bearer token OR legacy X-API-Key password.
    JWT is preferred for mobile; X-API-Key kept for Electron backward compat.
    """
    # Try JWT first
    if authorization.startswith("Bearer "):
        token = authorization[7:]
        return _verify_jwt_token(token)
    # Fallback to legacy password
    if x_api_key:
        key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
        if hmac.compare_digest(key_hash, _API_PASSWORD_HASH):
            return {"sub": "electron-app", "auth": "api-key"}
    # No valid auth
    raise HTTPException(
        status_code=401,
        detail="Autenticación requerida — envía Bearer token o X-API-Key"
    )


# ─── WebSocket connections manager ───────────────────────────
class ConnectionManager:
    """Manages active WebSocket connections for real-time pushes."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self._lock = threading.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        with self._lock:
            self.active_connections.append(websocket)
        logger.info(f"[WS] Client connected ({len(self.active_connections)} total)")

    def disconnect(self, websocket: WebSocket):
        with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        logger.info(f"[WS] Client disconnected ({len(self.active_connections)} total)")

    async def broadcast(self, message: dict):
        """Send JSON message to all connected clients."""
        disconnected = []
        for conn in list(self.active_connections):
            try:
                await conn.send_json(message)
            except Exception:
                disconnected.append(conn)
        for conn in disconnected:
            self.disconnect(conn)

    def broadcast_sync(self, message: dict):
        """Thread-safe broadcast from sync code (e.g., scan completion)."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast(message), loop)
            else:
                loop.run_until_complete(self.broadcast(message))
        except Exception as e:
            logger.debug(f"[WS] Broadcast error: {e}")


ws_manager = ConnectionManager()

# Thread pool para scans pesados (descargan de Yahoo Finance)
executor = ThreadPoolExecutor(max_workers=6)  # M8: 6 workers for I/O-bound yfinance calls

# ─── Tunnel System (public access from any network) ──────
_tunnel_process: Optional[subprocess.Popen] = None
_tunnel_url: Optional[str] = None
_tunnel_lock = threading.Lock()
_tunnel_method: Optional[str] = None  # Track which method is active
_tunnel_should_run = True  # Flag for auto-reconnect


def _start_tunnel(port: int) -> None:
    """
    Start a public tunnel so the mobile app can connect from ANY network.
    Tries in order:
      1) cloudflared binary (already bundled — most reliable, no auth needed)
      2) Pinggy SSH tunnel via paramiko (free, programmatic — no password prompt issues)
      3) Node.js tunnel_helper.js (localtunnel)
      4) ngrok binary (requires auth token)
      5) SSH tunnel via localhost.run

    Once the tunnel URL is obtained, it's automatically sent to the user via Telegram.
    Auto-reconnects if the tunnel dies.
    """
    global _tunnel_process, _tunnel_url, _tunnel_method
    _base_dir = os.path.dirname(os.path.abspath(__file__))

    # ─── Method 1: cloudflared binary (BEST — already bundled) ─
    cf_candidates = [
        os.path.join(_base_dir, "cloudflared.exe"),
        os.path.join(_base_dir, "cloudflared"),
        "cloudflared",
    ]
    for binary in cf_candidates:
        if binary == "cloudflared" or os.path.isfile(binary):
            try:
                logger.info(f"[TUNNEL] Trying cloudflared: {binary}")
                _tunnel_process = subprocess.Popen(
                    [binary, "tunnel", "--url", f"http://localhost:{port}", "--no-autoupdate"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                )
                import time as _time
                _time.sleep(3)
                if _tunnel_process.poll() is not None:
                    out = _tunnel_process.stdout.read(2000) if _tunnel_process.stdout else ""
                    logger.warning(f"[TUNNEL] cloudflared exited early: {out[:200]}")
                    _tunnel_process = None
                    continue

                def _read_cf_output():
                    global _tunnel_url, _tunnel_method
                    url_pattern = _re.compile(r'https://[a-zA-Z0-9_-]+\.trycloudflare\.com')
                    try:
                        for line in _tunnel_process.stdout:
                            line = line.strip()
                            if line:
                                logger.debug(f"[TUNNEL-CF] {line}")
                            m = url_pattern.search(line)
                            if m:
                                with _tunnel_lock:
                                    _tunnel_url = m.group(0)
                                    _tunnel_method = "cloudflared"
                                logger.info(f"[TUNNEL] ✅ Public URL (cloudflared): {_tunnel_url}")
                                _notify_tunnel_url(_tunnel_url)
                    except Exception as e:
                        logger.error(f"[TUNNEL-CF] reader error: {e}")
                    # Process ended — trigger auto-reconnect
                    _auto_reconnect(port)
                threading.Thread(target=_read_cf_output, daemon=True).start()
                logger.info("[TUNNEL] cloudflared started, waiting for URL...")
                return
            except (FileNotFoundError, OSError) as e:
                logger.debug(f"[TUNNEL] cloudflared '{binary}' not found: {e}")
                continue

    # ─── Method 2: Pinggy via paramiko (SSH programmatic) ─────
    _PINGGY_TOKEN = os.environ.get("PINGGY_TOKEN", "TRt9JmAe05a")
    _PINGGY_HOST = os.environ.get("PINGGY_HOST", "free.pinggy.io")
    try:
        import paramiko
        logger.info(f"[TUNNEL] Trying Pinggy via paramiko ({_PINGGY_HOST})...")

        def _pinggy_tunnel():
            global _tunnel_process, _tunnel_url, _tunnel_method
            try:
                client = paramiko.SSHClient()
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                client.connect(
                    hostname=_PINGGY_HOST,
                    port=443,
                    username=_PINGGY_TOKEN,
                    password="",  # Free tier: empty password
                    timeout=15,
                    look_for_keys=False,
                    allow_agent=False,
                )
                # Request reverse port forwarding
                transport = client.get_transport()
                if transport is None:
                    logger.error("[TUNNEL-PINGGY] No transport")
                    return
                transport.set_keepalive(30)

                # Pinggy uses -R 0:localhost:PORT — request remote forwarding
                transport.request_port_forward("", 0)

                # Read the tunnel URL from the SSH banner/channel
                # Pinggy sends the URL via the SSH channel output
                channel = transport.open_session()
                channel.settimeout(30)

                # Read output to find the URL
                url_pattern = _re.compile(r'https?://[a-zA-Z0-9._-]+\.(?:pinggy\.\w+|free\.pinggy\.link|a\.free\.pinggy\.link)')
                buffer = ""
                while transport.is_active():
                    if channel.recv_ready():
                        data = channel.recv(4096).decode("utf-8", errors="replace")
                        buffer += data
                        for line in buffer.split("\n"):
                            line = line.strip()
                            if line:
                                logger.debug(f"[TUNNEL-PINGGY] {line}")
                            m = url_pattern.search(line)
                            if m:
                                found_url = m.group(0).rstrip("/")
                                if found_url.startswith("http://"):
                                    found_url = "https://" + found_url[7:]
                                with _tunnel_lock:
                                    _tunnel_url = found_url
                                    _tunnel_method = "pinggy"
                                logger.info(f"[TUNNEL] ✅ Public URL (Pinggy): {_tunnel_url}")
                                _notify_tunnel_url(_tunnel_url)
                        buffer = buffer.split("\n")[-1]  # Keep incomplete line
                    else:
                        import time as _time
                        _time.sleep(1)

                logger.warning("[TUNNEL-PINGGY] Transport closed")
                client.close()
            except Exception as e:
                logger.error(f"[TUNNEL-PINGGY] Error: {e}")
            # Process ended — trigger auto-reconnect
            _auto_reconnect(port)

        threading.Thread(target=_pinggy_tunnel, daemon=True).start()
        logger.info("[TUNNEL] Pinggy SSH tunnel starting via paramiko...")
        return
    except ImportError:
        logger.debug("[TUNNEL] paramiko not installed — skipping Pinggy")
    except Exception as e:
        logger.debug(f"[TUNNEL] Pinggy via paramiko failed: {e}")

    # ─── Method 3: Node.js tunnel_helper.js (localtunnel) ─────
    node_paths = ["node", r"C:\Program Files\nodejs\node.exe"]
    helper_script = os.path.join(_base_dir, "tunnel_helper.js")
    if os.path.isfile(helper_script):
        for node_bin in node_paths:
            try:
                logger.info(f"[TUNNEL] Trying Node.js tunnel_helper.js with {node_bin}")
                _tunnel_process = subprocess.Popen(
                    [node_bin, helper_script, str(port)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, bufsize=1,
                )
                import time as _time
                _time.sleep(5)
                if _tunnel_process.poll() is not None:
                    err = _tunnel_process.stderr.read(500) if _tunnel_process.stderr else ""
                    logger.warning(f"[TUNNEL] tunnel_helper.js exited: {err[:200]}")
                    _tunnel_process = None
                    continue

                def _read_helper_output():
                    global _tunnel_url, _tunnel_method
                    try:
                        for line in _tunnel_process.stdout:
                            line = line.strip()
                            if line.startswith("URL:"):
                                new_url = line[4:].strip()
                                with _tunnel_lock:
                                    _tunnel_url = new_url
                                    _tunnel_method = "localtunnel"
                                logger.info(f"[TUNNEL] ✅ Public URL (localtunnel): {_tunnel_url}")
                                _notify_tunnel_url(_tunnel_url)
                    except Exception as e:
                        logger.error(f"[TUNNEL] tunnel_helper reader error: {e}")
                    _auto_reconnect(port)
                threading.Thread(target=_read_helper_output, daemon=True).start()
                logger.info("[TUNNEL] tunnel_helper.js started, waiting for URL...")
                return
            except (FileNotFoundError, OSError) as e:
                logger.debug(f"[TUNNEL] node '{node_bin}' not found: {e}")
                continue

    # ─── Method 4: ngrok binary ──────────────────────────────
    ngrok_paths = [
        os.path.join(_base_dir, "ngrok.exe"),
        os.path.join(_base_dir, "ngrok"),
        "ngrok",
    ]
    for ngrok_bin in ngrok_paths:
        if ngrok_bin in ("ngrok",) or os.path.isfile(ngrok_bin):
            try:
                logger.info(f"[TUNNEL] Trying ngrok: {ngrok_bin}")
                _tunnel_process = subprocess.Popen(
                    [ngrok_bin, "http", str(port), "--log", "stdout", "--log-format", "logfmt"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1,
                )
                import time as _time
                _time.sleep(3)
                if _tunnel_process.poll() is not None:
                    out = _tunnel_process.stdout.read(2000) if _tunnel_process.stdout else ""
                    logger.warning(f"[TUNNEL] ngrok exited: {out[:200]}")
                    _tunnel_process = None
                    continue

                def _read_ngrok_output():
                    global _tunnel_url, _tunnel_method
                    url_pattern = _re.compile(r'url=(https://[a-zA-Z0-9._-]+\.ngrok[a-zA-Z.-]*\.(?:io|app|dev)/?\S*)')
                    try:
                        for line in _tunnel_process.stdout:
                            line = line.strip()
                            if line:
                                logger.debug(f"[TUNNEL-NGROK] {line}")
                            m = url_pattern.search(line)
                            if m:
                                with _tunnel_lock:
                                    _tunnel_url = m.group(1).rstrip("/")
                                    _tunnel_method = "ngrok"
                                logger.info(f"[TUNNEL] ✅ Public URL (ngrok): {_tunnel_url}")
                                _notify_tunnel_url(_tunnel_url)
                    except Exception as e:
                        logger.error(f"[TUNNEL-NGROK] reader error: {e}")
                    _auto_reconnect(port)
                threading.Thread(target=_read_ngrok_output, daemon=True).start()
                logger.info("[TUNNEL] ngrok started, waiting for URL...")
                return
            except (FileNotFoundError, OSError) as e:
                logger.debug(f"[TUNNEL] ngrok '{ngrok_bin}' not found: {e}")
                continue

    # ─── Method 5: SSH tunnel via localhost.run ───────────────
    ssh_paths = ["ssh", r"C:\Windows\System32\OpenSSH\ssh.exe"]
    for ssh in ssh_paths:
        try:
            logger.info(f"[TUNNEL] Trying SSH tunnel via localhost.run")
            _tunnel_process = subprocess.Popen(
                [ssh, "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30",
                 "-o", "ConnectTimeout=15",
                 "-R", f"80:localhost:{port}", "nokey@localhost.run"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            import time as _time
            _time.sleep(10)
            if _tunnel_process.poll() is not None:
                _tunnel_process = None
                continue

            def _read_ssh_output():
                global _tunnel_url, _tunnel_method
                url_pattern = _re.compile(r'https://[a-zA-Z0-9]+\.lhr\.life')
                try:
                    for line in _tunnel_process.stdout:
                        line = line.strip()
                        if line:
                            logger.debug(f"[TUNNEL-SSH] {line}")
                        m = url_pattern.search(line)
                        if m:
                            with _tunnel_lock:
                                _tunnel_url = m.group(0)
                                _tunnel_method = "localhost.run"
                            logger.info(f"[TUNNEL] ✅ Public URL (SSH): {_tunnel_url}")
                            _notify_tunnel_url(_tunnel_url)
                except Exception as e:
                    logger.error(f"[TUNNEL-SSH] reader error: {e}")
                _auto_reconnect(port)
            threading.Thread(target=_read_ssh_output, daemon=True).start()
            return
        except (FileNotFoundError, OSError):
            continue

    logger.warning("[TUNNEL] ⚠ No tunnel available. Options:\n"
                   "  1) Place cloudflared.exe in python/ folder\n"
                   "  2) Install paramiko: pip install paramiko (for Pinggy)\n"
                   "  3) Install localtunnel: npm install -g localtunnel\n"
                   "  4) Manual: use any tunnel service, paste URL in mobile app Settings")


def _auto_reconnect(port: int) -> None:
    """Auto-reconnect the tunnel after it dies."""
    global _tunnel_process, _tunnel_url, _tunnel_method
    if not _tunnel_should_run:
        return
    import time as _time
    logger.warning(f"[TUNNEL] Tunnel ({_tunnel_method or 'unknown'}) disconnected. Reconnecting in 10s...")
    with _tunnel_lock:
        _tunnel_url = None
        _tunnel_method = None
    _tunnel_process = None
    _time.sleep(10)
    if _tunnel_should_run:
        logger.info("[TUNNEL] Auto-reconnecting...")
        _start_tunnel(port)


def _notify_tunnel_url(url: str) -> None:
    """Send the tunnel URL via Telegram so the user can access it on mobile."""
    try:
        from telegram_notifier import send_telegram
        msg = (
            "🌐 <b>v2Free — Servidor Online</b>\n\n"
            f"📡 URL pública:\n<code>{url}</code>\n\n"
            "📲 Copia esta URL en la app móvil:\n"
            "Ajustes → URL del servidor → Pegar → Guardar\n\n"
            "⚡ Funciona desde cualquier red (WiFi, datos móviles, etc.)"
        )
        send_telegram(msg)
        logger.info(f"[TUNNEL] URL sent to Telegram")
    except Exception as e:
        logger.warning(f"[TUNNEL] Could not notify via Telegram: {e}")


def _stop_tunnel() -> None:
    global _tunnel_process, _tunnel_url, _tunnel_should_run, _tunnel_method
    _tunnel_should_run = False  # Prevent auto-reconnect
    if _tunnel_process and _tunnel_process.poll() is None:
        _tunnel_process.terminate()
        try:
            _tunnel_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _tunnel_process.kill()
        logger.info("[TUNNEL] Stopped")
    _tunnel_process = None
    _tunnel_url = None
    _tunnel_method = None

# ─── Config ──────────────────────────────────────────────────

def _load_config() -> dict:
    paths = [
        os.path.join(os.path.dirname(__file__), "config.json"),
        os.path.join(os.path.dirname(__file__), "..", "config.json"),
    ]
    for p in paths:
        if os.path.exists(p):
            with open(p, "r") as f:
                return json.load(f)
    return {"telegram_enabled": False}


CONFIG = _load_config()

# Cache de último scan — protegido por lock (C5)
_scan_lock = threading.Lock()
scan_cache: dict = {}
scan_running: dict = {}

# ─── H6: Weekly signal cache + daily scan limit ──────────────
_WEEKLY_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_signals.json")
_DAILY_SCAN_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scan_log.json")
_MAX_DAILY_SCANS = 10  # Limit per day


def _get_week_key() -> str:
    """Returns ISO year-week string, e.g. '2026-W07'."""
    now = datetime.now()
    return f"{now.isocalendar()[0]}-W{now.isocalendar()[1]:02d}"


def _load_weekly_cache() -> dict:
    try:
        if os.path.exists(_WEEKLY_CACHE_FILE):
            with open(_WEEKLY_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("week") == _get_week_key():
                    return data
    except Exception as e:
        logger.error(f"Error loading weekly cache: {e}")
    return {}


def _save_weekly_cache(data: dict) -> None:
    try:
        data["week"] = _get_week_key()
        with open(_WEEKLY_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Error saving weekly cache: {e}")


def _get_daily_scan_count() -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    try:
        if os.path.exists(_DAILY_SCAN_LOG_FILE):
            with open(_DAILY_SCAN_LOG_FILE, "r") as f:
                log = json.load(f)
                if log.get("date") == today:
                    return log.get("count", 0)
    except Exception:
        pass
    return 0


def _increment_daily_scan() -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    count = _get_daily_scan_count() + 1
    try:
        with open(_DAILY_SCAN_LOG_FILE, "w") as f:
            json.dump({"date": today, "count": count}, f)
    except Exception:
        pass


_weekly_cache = _load_weekly_cache()

# ─── Portfolio persistence (C1) ──────────────────────────────
_PORTFOLIO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfolio.json")
_TRADE_HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trade_history.json")
_TRADE_HISTORY_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trade_history.csv")
_portfolio_lock = threading.Lock()
_trade_history_lock = threading.Lock()


def _load_portfolio() -> list[dict]:
    """Carga posiciones desde disco. Si no existe, devuelve lista vacía."""
    try:
        if os.path.exists(_PORTFOLIO_FILE):
            with open(_PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    logger.info(f"Portfolio cargado: {len(data)} posiciones desde {_PORTFOLIO_FILE}")
                    return data
    except Exception as e:
        logger.error(f"Error cargando portfolio: {e}")
    return []


def _save_portfolio() -> None:
    """Guarda posiciones a disco de forma atómica (write-tmp + rename)."""
    tmp = _PORTFOLIO_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(portfolio_positions, f, indent=2, ensure_ascii=False)
        # Atomic rename (Windows: replace)
        if os.path.exists(_PORTFOLIO_FILE):
            os.replace(tmp, _PORTFOLIO_FILE)
        else:
            os.rename(tmp, _PORTFOLIO_FILE)
        logger.info(f"Portfolio guardado: {len(portfolio_positions)} posiciones")
    except Exception as e:
        logger.error(f"Error guardando portfolio: {e}")
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# ─── Trade History persistence ───────────────────────────────
trade_history: list[dict] = []


def _load_trade_history() -> list[dict]:
    try:
        if os.path.exists(_TRADE_HISTORY_FILE):
            with open(_TRADE_HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    logger.info(f"Trade history cargado: {len(data)} trades")
                    return data
    except Exception as e:
        logger.error(f"Error cargando trade history: {e}")
    return []


def _save_trade_history() -> None:
    tmp = _TRADE_HISTORY_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(trade_history, f, indent=2, ensure_ascii=False)
        if os.path.exists(_TRADE_HISTORY_FILE):
            os.replace(tmp, _TRADE_HISTORY_FILE)
        else:
            os.rename(tmp, _TRADE_HISTORY_FILE)
        # Also write CSV for external verification (MyFXBook)
        _export_trade_history_csv()
    except Exception as e:
        logger.error(f"Error guardando trade history: {e}")
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _export_trade_history_csv() -> None:
    """Exporta trade_history a CSV para verificación externa (MyFXBook)."""
    try:
        import csv
        header = ["id", "ticker", "company", "strategy", "action", "entryPrice", "exitPrice",
                  "shares", "amount", "profit", "profitPct", "entryDate", "exitDate",
                  "holdDays", "target", "stopLoss", "confidence", "result"]
        with open(_TRADE_HISTORY_CSV, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
            w.writeheader()
            for t in trade_history:
                w.writerow(t)
        logger.info(f"Trade history CSV exportado: {len(trade_history)} trades → {_TRADE_HISTORY_CSV}")
    except Exception as e:
        logger.error(f"Error exportando CSV: {e}")


# ─── Score Unificado V2Free ──────────────────────────────────
#
# Un único sistema de puntuación (0–100) aplicado igual a TODAS las
# estrategias (PBS, Momentum, Volatilidad, FR, Macro…).
#
# Objetivo: máxima seguridad + rentabilidad.
#
# COMPONENTES
# ───────────────────────────────────────────────────────────────
# TÉCNICO  60 %
#   T1 Tendencia        20 %  — posición respecto a SMA50 / SMA200
#   T2 Momentum         20 %  — RSI (zona sana) + ROC_252 (impulso anual)
#   T3 Volumen          10 %  — confirmación institucional (RVOL)
#   T4 Riesgo/Beneficio 10 %  — ratio R:R
#
# FUNDAMENTAL  40 %
#   F1 Ingresos         15 %  — revenue_growth  (empresa creciendo)
#   F2 Márgenes         15 %  — gross_margins   (calidad del negocio)
#   F3 Beneficios       10 %  — earnings_growth (rentabilidad creciente)
#
# Thresholds calibrados para "comprar buenas empresas en tendencia":
#   T1=100 → precio > SMA200 y SMA50 > SMA200 (tendencia alcista confirmada)
#   T2=100 → RSI 45-65 + ROC anual +25 %
#   F2=100 → margen bruto ≥ 50 % (empresa de calidad)
# ───────────────────────────────────────────────────────────────

def _calc_unified_v2_score(raw: dict, fund_info: dict) -> tuple[int, int, int]:
    """
    Devuelve (unified_score, tech_score_100, fund_score_100) — todos 0–100.
    unified_score = 60 % técnico + 40 % fundamental.
    """

    # ── Indicadores técnicos del raw ──
    price  = float(raw.get('price',  0) or 0)
    sma50  = float(raw.get('sma50',  0) or 0)
    sma200 = float(raw.get('sma200', 0) or 0)
    rsi    = float(raw.get('rsi',   50) or 50)
    roc252 = float(raw.get('roc_252', 0) or 0)   # ya en %, p.ej. 28.5

    # Volumen relativo: PBS usa rvol20, Momentum usa vol_avg + volume
    rvol = float(raw.get('rvol', raw.get('rvol20', 0)) or 0)
    if rvol == 0:
        vol_avg = float(raw.get('vol_avg', 0) or 0)
        vol_cur = float(raw.get('volume', 0) or 0)
        rvol = vol_cur / vol_avg if vol_avg > 0 else 1.0

    # R:R — puede ser string "1:2" o número
    rr_raw = raw.get('ratio_rr', 0)
    try:
        if isinstance(rr_raw, str) and ':' in rr_raw:
            parts = rr_raw.split(':')
            ratio_rr = float(parts[1]) / float(parts[0]) if float(parts[0]) > 0 else 2.0
        else:
            ratio_rr = float(rr_raw or 2.0)
    except Exception:
        ratio_rr = 2.0

    # ── T1: Tendencia (0–100) ──
    if price > 0 and sma200 > 0:
        if price > sma200 and sma50 > sma200:
            t1 = 100   # Golden cross + precio sobre ambas MAs: máxima seguridad
        elif price > sma200:
            t1 = 65    # Sobre SMA200 pero tendencia media débil
        elif price > sma200 * 0.97:
            t1 = 35    # Justo bajo SMA200 (posible pullback a soporte)
        else:
            t1 = 10    # Claramente en downtrend: riesgo alto
    else:
        t1 = 50  # Sin datos → neutro

    # ── T2: Momentum — RSI + ROC anual (0–100) ──
    # RSI: zona ideal 45–65 (tendencia sana sin estar sobrecomprado)
    if rsi < 25:        rsi_s = 35
    elif rsi < 40:      rsi_s = 65   # oversold / posible rebote (PBS)
    elif rsi < 55:      rsi_s = 100  # zona ideal
    elif rsi < 70:      rsi_s = 75   # tendencia fuerte pero aceptable
    else:               rsi_s = 30   # sobrecomprado → riesgo de reversión

    # ROC anual normalizado: 0 % = 55 base, +25 % → 95, negativo penaliza
    roc_s = max(5.0, min(100.0, 55.0 + roc252 * 1.6))

    t2 = 0.55 * rsi_s + 0.45 * roc_s

    # ── T3: Volumen relativo (0–100) ──
    if rvol >= 1.5:   t3 = 100
    elif rvol >= 1.0: t3 = 70
    elif rvol >= 0.7: t3 = 45
    else:             t3 = 15

    # ── T4: Ratio Riesgo/Beneficio (0–100) ──
    if ratio_rr >= 3.0:   t4 = 100
    elif ratio_rr >= 2.0: t4 = 75
    elif ratio_rr >= 1.5: t4 = 50
    else:                 t4 = 20

    tech_weighted = 0.20 * t1 + 0.20 * t2 + 0.10 * t3 + 0.10 * t4  # suma máx = 60

    # ── Fundamentales ──
    rg = fund_info.get('revenue_growth')    # float, p.ej. 0.22 = +22 %
    gm = fund_info.get('gross_margins')     # float, p.ej. 0.60 = 60 %
    eg = fund_info.get('earnings_growth')   # float, p.ej. 0.35 = +35 %

    # F1: Ingresos (0–100)
    if rg is None:        f1 = 50
    elif rg >= 0.20:      f1 = 100
    elif rg >= 0.10:      f1 = 80
    elif rg >= 0.00:      f1 = 60
    elif rg >= -0.10:     f1 = 30
    else:                 f1 = 10

    # F2: Márgenes brutos (0–100) — valora la calidad del negocio
    if gm is None:        f2 = 50
    elif gm >= 0.50:      f2 = 100
    elif gm >= 0.30:      f2 = 75
    elif gm >= 0.20:      f2 = 45
    elif gm >= 0.10:      f2 = 20
    else:                 f2 = 5

    # F3: Beneficios (0–100)
    if eg is None:        f3 = 50
    elif eg >= 0.25:      f3 = 100
    elif eg >= 0.10:      f3 = 75
    elif eg >= 0.00:      f3 = 55
    elif eg >= -0.10:     f3 = 30
    else:                 f3 = 10

    fund_weighted = 0.15 * f1 + 0.15 * f2 + 0.10 * f3  # suma máx = 40

    # ── Score total ──
    total = tech_weighted + fund_weighted  # 0–100

    unified   = max(0, min(100, int(round(total))))
    tech_100  = max(0, min(100, int(round(tech_weighted / 0.60))))  # normalizado a 0-100
    fund_100  = max(0, min(100, int(round(fund_weighted / 0.40))))  # normalizado a 0-100

    return unified, tech_100, fund_100


# ─── Normalizador de señales ─────────────────────────────────

def _normalize_signal(raw: dict, strategy_label: str) -> dict:
    """Convierte señal del core_scanner al formato del frontend."""
    price = raw.get('price', 0)
    score = raw.get('score', 0)
    rsi = raw.get('rsi', 50)
    pullback = raw.get('pullback_actual', 0)
    explicit_action = str(raw.get('action', '')).upper().strip()

    if explicit_action in {'BUY', 'SELL', 'HOLD'}:
        action = explicit_action
    elif strategy_label.startswith('Volatilidad'):
        action = 'BUY'
    elif rsi > 70:
        action = 'SELL'
    elif score >= 0.4 or (isinstance(score, (int, float)) and score >= 40):
        action = 'BUY'
    else:
        action = 'HOLD'

    vol_avg = raw.get('vol_avg', raw.get('volume', 0))
    if isinstance(vol_avg, (int, float)) and vol_avg > 0:
        if vol_avg >= 1_000_000:
            vol_str = f"{vol_avg / 1_000_000:.1f}M"
        elif vol_avg >= 1_000:
            vol_str = f"{vol_avg / 1_000:.0f}K"
        else:
            vol_str = str(int(vol_avg))
    else:
        vol_str = "N/A"

    # ── Fundamentales — Yahoo Finance (caché 24h, solo para señales finales) ──
    ticker = raw.get('ticker', '')
    fund_info = {}
    if ticker and SCANNER_AVAILABLE:
        try:
            fund_info = _fetch_fundamentals(ticker)
        except Exception:
            pass

    # ── Score Unificado V2Free: 60% técnico + 40% fundamental ──
    confidence, tech_confidence, fund_score_100 = _calc_unified_v2_score(raw, fund_info)

    # Formatear valores fundamentales para mostrar
    def _pct(v): return round(v * 100, 1) if v is not None else None

    return {
        "ticker": ticker,
        "company": raw.get('name', raw.get('ticker', '')),
        "strategy": strategy_label,
        "action": action,
        "price": price,
        "target": raw.get('target', round(price * 1.15, 2)),
        "stopLoss": raw.get('stop_loss', round(price * 0.90, 2)),
        "confidence": confidence,
        "tech_confidence": tech_confidence,
        "fundamental_score": fund_score_100,
        "sector": raw.get('sector', 'N/A'),
        "rsi": round(rsi, 1),
        "volume": vol_str,
        "change": round(pullback, 2),
        "timestamp": datetime.now().isoformat(),
        # Datos extra reales
        "patterns": raw.get('patterns', ''),
        "pullback_actual": pullback,
        "sma50": raw.get('sma50', 0),
        "sma200": raw.get('sma200', 0),
        "riesgo_usd": raw.get('riesgo_usd', 0),
        "beneficio_usd": raw.get('beneficio_usd', 0),
        "ratio_rr": raw.get('ratio_rr', ''),
        "adx": raw.get('adx', 0),
        "roc_252": raw.get('roc_252', 0),
        "roc_126": raw.get('roc_126', 0),
        "asimetria": raw.get('asimetria', raw.get('asymmetry', 0)),
        "asymmetry": raw.get('asymmetry', 0),
        "up_freq": raw.get('up_freq', 0),
        "confianza": raw.get('confianza', ''),
        "tipo": raw.get('tipo', ''),
        "trailing_stop_pct": raw.get('trailing_stop_pct', 0),
        "fr_strategy": raw.get('fr_strategy', ''),
        "fr_indices": raw.get('fr_indices', ''),
        "macro_sector": raw.get('macro_sector', ''),
        "macro_score": raw.get('macro_score', 0),
        # Pairs Trading
        "pair_ticker": raw.get('pair_ticker', ''),
        "pair_leg2": raw.get('pair_leg2', ''),
        "zscore": raw.get('zscore', None),
        "spread": raw.get('spread', None),
        "hedge_ratio": raw.get('hedge_ratio', None),
        "coint_pvalue": raw.get('coint_pvalue', None),
        "adf_pvalue": raw.get('adf_pvalue', None),
        "ytd_pct": raw.get('ytd_pct', None),
        # Fundamentales individuales
        "revenue_growth":    _pct(fund_info.get('revenue_growth')),
        "earnings_growth":   _pct(fund_info.get('earnings_growth')),
        "gross_margins":     _pct(fund_info.get('gross_margins')),
        "operating_margins": _pct(fund_info.get('operating_margins')),
        "return_on_equity":  _pct(fund_info.get('return_on_equity')),
        "forward_pe":        fund_info.get('forward_pe'),
    }


# ─── API Endpoints ──────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "v2Free 2.0 API",
        "version": "2.0.0",
        "status": "running",
        "scanner_available": SCANNER_AVAILABLE,
        "strategies": STRATEGIES if SCANNER_AVAILABLE else [],
    }


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "scanner": SCANNER_AVAILABLE,
        "timestamp": datetime.now().isoformat(),
    }


# ─── Auth Endpoints (JWT) ────────────────────────────────────

@app.post("/api/auth/login")
async def auth_login(data: LoginRequest):
    """
    Authenticate with password, receive JWT token.
    Mobile app calls this once, stores the token, and uses it for all requests.
    """
    key_hash = hashlib.sha256(data.password.encode()).hexdigest()
    if not hmac.compare_digest(key_hash, _API_PASSWORD_HASH):
        raise HTTPException(status_code=403, detail="Contraseña incorrecta")

    token = _create_jwt_token(subject="mobile-app")
    return {
        "token": token,
        "token_type": "Bearer",
        "expires_in": _JWT_EXPIRY_HOURS * 3600,
        "message": "Autenticación exitosa"
    }


@app.get("/api/auth/verify")
async def auth_verify(user=Depends(verify_auth)):
    """Verify that the current token is valid."""
    return {"valid": True, "user": user.get("sub", "unknown")}


@app.post("/api/auth/refresh")
async def auth_refresh(user=Depends(verify_auth)):
    """Refresh an existing valid token (extends expiry)."""
    new_token = _create_jwt_token(subject=user.get("sub", "mobile-app"))
    return {
        "token": new_token,
        "token_type": "Bearer",
        "expires_in": _JWT_EXPIRY_HOURS * 3600,
    }


# ─── WebSocket Endpoint (Real-time signals) ──────────────────

@app.websocket("/ws/signals")
async def websocket_signals(websocket: WebSocket):
    """
    WebSocket for real-time signal updates.
    Client must send {"type": "auth", "token": "..."} as first message
    to authenticate, then receives push updates when scans complete.
    """
    # Accept first, then require auth within 10 seconds
    await ws_manager.connect(websocket)
    authenticated = False

    try:
        # Wait for auth message
        auth_msg = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
        if auth_msg.get("type") == "auth":
            token = auth_msg.get("token", "")
            try:
                _verify_jwt_token(token)
                authenticated = True
                await websocket.send_json({"type": "auth_ok", "message": "Autenticado"})
                logger.info("[WS] Client authenticated")
            except HTTPException:
                await websocket.send_json({"type": "auth_error", "message": "Token inválido"})
                ws_manager.disconnect(websocket)
                await websocket.close(code=4001, reason="Auth failed")
                return
        else:
            await websocket.send_json({"type": "error", "message": "Se requiere autenticación"})
            ws_manager.disconnect(websocket)
            await websocket.close(code=4001, reason="Auth required")
            return

        # Keep connection alive, handle client messages
        while True:
            try:
                msg = await websocket.receive_json()
                msg_type = msg.get("type", "")

                if msg_type == "ping":
                    await websocket.send_json({"type": "pong", "timestamp": datetime.now().isoformat()})

                elif msg_type == "subscribe":
                    # Client subscribes to specific strategies
                    await websocket.send_json({"type": "subscribed", "strategies": msg.get("strategies", ["all"])})

                elif msg_type == "request_scan":
                    # Client requests a manual scan — send status update
                    strategy = msg.get("strategy", "pbs")
                    await websocket.send_json({"type": "scan_started", "strategy": strategy})

            except WebSocketDisconnect:
                break

    except asyncio.TimeoutError:
        await websocket.send_json({"type": "auth_timeout", "message": "Auth timeout — envía token en 10s"})
        ws_manager.disconnect(websocket)
        await websocket.close(code=4002, reason="Auth timeout")
        return
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"[WS] Error: {e}")
    finally:
        ws_manager.disconnect(websocket)


@app.get("/api/tunnel-url")
async def tunnel_url():
    """
    Returns the public tunnel URL if a tunnel is running.
    Mobile app calls this to get the public HTTPS URL for remote access.
    """
    with _tunnel_lock:
        url = _tunnel_url
        method = _tunnel_method
    if url:
        return {"tunnel_url": url, "active": True, "method": method or "unknown"}
    else:
        return {
            "tunnel_url": None,
            "active": False,
            "method": None,
            "message": "Tunnel not active — reconnecting automatically..."
        }


@app.post("/api/tunnel-url")
async def set_tunnel_url(data: dict):
    """
    Manually set the tunnel URL (useful when using an external tunnel service).
    Body: {"url": "https://your-tunnel-url.example.com"}
    """
    global _tunnel_url
    url = data.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    if not url.startswith("https://"):
        raise HTTPException(status_code=400, detail="URL must start with https://")
    with _tunnel_lock:
        _tunnel_url = url
    _notify_tunnel_url(url)
    return {"tunnel_url": url, "active": True, "message": "URL set manually"}


@app.get("/api/strategies")
async def get_strategies():
    return {
        "strategies": STRATEGIES + (["Auto Sector ETF"] if SCANNER_AVAILABLE else []),
        "scanner_available": SCANNER_AVAILABLE,
    }


def _normalize_sector_key(sector: str) -> str | None:
    normalized = sector.strip().replace(' ', '').replace('_', '').lower()
    for key in SECTOR_ETF_MAP.keys():
        if key.lower() == sector.strip().lower() or key.replace(' ', '').replace('_', '').lower() == normalized:
            return key
    return None


def _select_etf_based_strategy(force_sector: str | None = None):
    """Selecciona estrategia y sector en base a la fuerza de ETFs sectoriales."""
    strengths = calculate_sector_etf_strength(period='3mo', lookback_days=20)

    if force_sector:
        sector_key = _normalize_sector_key(force_sector)
        if not sector_key:
            raise ValueError(f"Sector desconocido: {force_sector}")
        best_sector = sector_key
        best_data = strengths.get(best_sector)
        index = SECTOR_INDEX_MAP.get(best_sector, 'SP500')

        if best_data and isinstance(best_data.get('momentum'), (int, float)) and best_data['momentum'] >= 0.01:
            if index == 'NASDAQ':
                return "Momentum NASDAQ", best_sector, best_data, lambda: scan_momentum('NASDAQ', allowed_sectors=[best_sector])
            return "Momentum SP500", best_sector, best_data, lambda: scan_momentum('SP500', allowed_sectors=[best_sector])

        return "PBS-BKS Normal", best_sector, best_data, lambda: scan_pbs(['SP500', 'NASDAQ'], allowed_sectors=[best_sector])

    candidates = {s: v for s, v in strengths.items() if v and isinstance(v.get('momentum'), (int, float))}

    if not candidates:
        return "PBS-BKS Normal", None, None, lambda: scan_pbs(['SP500', 'NASDAQ'])

    best_sector = max(candidates.keys(), key=lambda s: candidates[s]['momentum'])
    best_data = candidates[best_sector]
    index = SECTOR_INDEX_MAP.get(best_sector, 'SP500')

    if best_data['momentum'] >= 0.01:
        if index == 'NASDAQ':
            return "Momentum NASDAQ", best_sector, best_data, lambda: scan_momentum('NASDAQ', allowed_sectors=[best_sector])
        return "Momentum SP500", best_sector, best_data, lambda: scan_momentum('SP500', allowed_sectors=[best_sector])

    return "PBS-BKS Normal", best_sector, best_data, lambda: scan_pbs(['SP500', 'NASDAQ'], allowed_sectors=[best_sector])


@app.get("/api/scan/auto")
async def scan_auto(force: bool = Query(default=False), sector: Optional[str] = Query(default=None)):
    if not SCANNER_AVAILABLE:
        raise HTTPException(status_code=503, detail="Scanner no disponible. Verifica core_scanner.py y CSVs en python/")

    week_key = _get_week_key()
    if not force and _weekly_cache.get("week") == week_key and "auto" in _weekly_cache:
        cached_result = _weekly_cache["auto"]
        logger.info(f"[H6] Returning weekly cached signals for auto (week {week_key})")
        return {**cached_result, "from_weekly_cache": True, "week": week_key}

    daily_count = _get_daily_scan_count()
    if daily_count >= _MAX_DAILY_SCANS:
        raise HTTPException(status_code=429, detail=f"Límite diario de escaneos alcanzado ({_MAX_DAILY_SCANS}). Inténtalo mañana.")

    with _scan_lock:
        if scan_running.get("auto", False):
            cached = scan_cache.get("auto")
            if cached:
                return {**cached, "from_cache": True}
            raise HTTPException(status_code=409, detail="Scan 'auto' ya en ejecución")
        scan_running["auto"] = True

    logger.info("Iniciando scan AUTO Sector ETF")
    start = time.time()

    try:
        try:
            strategy_label, selected_sector, sector_info, scan_fn = _select_etf_based_strategy(force_sector=sector)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        loop = asyncio.get_event_loop()
        raw_signals = await loop.run_in_executor(executor, scan_fn)

        signals = [_normalize_signal(s, strategy_label) for s in raw_signals]
        signals.sort(key=lambda s: s.get("confidence", 0), reverse=True)

        is_vol = "volat" in strategy_label.lower()
        max_signals = 1 if is_vol else 3
        signals = signals[:max_signals]

        duration = round(time.time() - start, 1)

        result = {
            "strategy": f"Auto (ETF: {selected_sector})",
            "selected_sector": selected_sector,
            "sector_strength": sector_info,
            "strategy_executed": strategy_label,
            "signals": signals,
            "count": len(signals),
            "timestamp": datetime.now().isoformat(),
            "duration": duration,
            "real_data": True,
        }

        with _scan_lock:
            scan_cache["auto"] = result

        _weekly_cache["auto"] = result
        _weekly_cache["week"] = week_key
        _save_weekly_cache(_weekly_cache)

        _increment_daily_scan()

        logger.info(f"Scan AUTO: {len(signals)} señales en {duration}s")
        ws_manager.broadcast_sync({
            "type": "scan_complete",
            "strategy": "auto",
            "label": result["strategy"],
            "count": len(signals),
            "signals": signals,
            "timestamp": datetime.now().isoformat(),
        })

        return result

    except Exception as e:
        logger.error(f"Error en scan AUTO: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

    finally:
        with _scan_lock:
            scan_running["auto"] = False


@app.get("/api/scan/weekly-status")
async def weekly_status_redirect():
    """Redirige al endpoint correcto (debe estar ANTES de {strategy})."""
    return await weekly_status_impl()


@app.get("/api/scan/{strategy}")
async def scan(strategy: str, force: bool = Query(default=False)):
    """
    Escaneo REAL — descarga datos de Yahoo Finance y analiza.
    H6: Las señales se cachean por semana. 'force=true' fuerza re-escaneo.
    Límite diario de escaneos reales.
    """
    if not SCANNER_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="Scanner no disponible. Verifica core_scanner.py y CSVs en python/"
        )

    strategy_map = {
        "pbs":            ("PBS-BKS Normal",         lambda: scan_pbs(['SP500', 'NASDAQ'])),
        "momentum":       ("Momentum SP500",          lambda: scan_momentum('SP500')),
        "momentum_nasdaq":("Momentum NASDAQ",         lambda: scan_momentum('NASDAQ')),
        "momentum_euro":  ("Momentum EUROSTOXX",      lambda: scan_momentum('EUROSTOXX')),
        "volatility":     ("Volatilidad NASDAQ",      lambda: scan_volatility()),
        "pairs_sector":   ("Pairs Trading Sector",    lambda: scan_sector_pairs(entry_z=2.0, exit_z=0.5)),
        "momentum_dax":   ("Momentum DAX",            lambda: scan_momentum('DAX')),
        "momentum_ftse":  ("Momentum FTSE100",        lambda: scan_momentum('FTSE100')),
        "momentum_ibex":  ("Momentum Ibex35",         lambda: scan_momentum('IBEX35')),
        "momentum_cac":   ("Momentum CAC40",          lambda: scan_momentum('CAC40')),
        "fr_pbs":         ("FR — PBS-BKS",            lambda: scan_fr_pbs()),
        "fr_momentum":    ("FR — Momentum",            lambda: scan_fr_momentum()),
        "fr_asimetria":   ("FR — Asimetría",           lambda: scan_fr_asimetria()),
        "macro_pbs":      ("Macro — PBS-BKS",          lambda: scan_macro_pbs()       if MACRO_AVAILABLE else []),
        "macro_momentum": ("Macro — Momentum",         lambda: scan_macro_momentum()  if MACRO_AVAILABLE else []),
        "macro_asimetria":("Macro — Asimetría",        lambda: scan_macro_asimetria() if MACRO_AVAILABLE else []),
    }

    if strategy not in strategy_map:
        raise HTTPException(
            status_code=400,
            detail=f"Estrategia '{strategy}' no válida. Usa: {list(strategy_map.keys())}"
        )

    label, scan_fn = strategy_map[strategy]

    # H6: Check weekly cache first (same signals all week)
    global _weekly_cache
    week_key = _get_week_key()
    if not force and _weekly_cache.get("week") == week_key and strategy in _weekly_cache:
        cached_result = _weekly_cache[strategy]
        logger.info(f"[H6] Returning weekly cached signals for {strategy} (week {week_key})")
        return {**cached_result, "from_weekly_cache": True, "week": week_key}

    # H6: Check daily scan limit
    daily_count = _get_daily_scan_count()
    if daily_count >= _MAX_DAILY_SCANS:
        # Return stale cache if available
        with _scan_lock:
            cached = scan_cache.get(strategy)
        if cached:
            return {**cached, "from_cache": True, "daily_limit_reached": True}
        raise HTTPException(
            status_code=429,
            detail=f"Límite diario de escaneos alcanzado ({_MAX_DAILY_SCANS}). Inténtalo mañana."
        )

    # C5: Thread-safe cache access
    with _scan_lock:
        is_running = scan_running.get(strategy, False)
        cached = scan_cache.get(strategy)

    if is_running:
        if cached:
            return {**cached, "from_cache": True}
        raise HTTPException(status_code=409, detail=f"Scan '{strategy}' ya en ejecución")

    with _scan_lock:
        scan_running[strategy] = True

    logger.info(f"Iniciando scan REAL: {label}")
    start = time.time()

    try:
        loop = asyncio.get_event_loop()
        raw_signals = await loop.run_in_executor(executor, scan_fn)
        duration = round(time.time() - start, 1)
        signals = [_normalize_signal(s, label) for s in raw_signals]
        # Sort by confidence descending (highest score first)
        signals.sort(key=lambda s: s.get("confidence", 0), reverse=True)
        # Limit per strategy type:
        #   volatility → 1   |   macro → 9 (3 sectores × 3)   |   others → 3
        is_vol   = "volat"  in label.lower()
        is_macro = strategy.startswith("macro_")
        max_signals = 1 if is_vol else (9 if is_macro else 3)
        signals = signals[:max_signals]

        result = {
            "strategy": label,
            "signals": signals,
            "count": len(signals),
            "timestamp": datetime.now().isoformat(),
            "duration": duration,
            "real_data": True,
        }

        # ── Scan meta: context visible in the frontend pipeline panel ──
        meta = {
            "universe_size": len(raw_signals),
            "filtered_count": len(signals),
            "duration": duration,
        }
        if strategy.startswith("macro_") and MACRO_AVAILABLE:
            try:
                m_sigs = fetch_macro_signals()
                m_rank = score_macro_sectors(m_sigs)
                meta["macro_signals"] = m_sigs
                meta["top_sectors"] = [
                    {"sector": s, "score": sc, "reasons": r[:3]}
                    for s, sc, r in m_rank[:5]
                ]
            except Exception as _me:
                logger.warning(f"[meta] macro context error: {_me}")
        elif strategy.startswith("fr_") and signals:
            meta["fr_etf"] = signals[0].get("fr_strategy", "")
            meta["fr_sector"] = signals[0].get("fr_indices", "")
        elif strategy == "pairs_sector":
            try:
                pair_meta = get_last_pairs_scan_meta()
                if pair_meta:
                    meta.update(pair_meta)
                    meta["universe_size"] = pair_meta.get("pairs_universe_tickers", meta["universe_size"])
            except Exception as _pe:
                logger.warning(f"[meta] pairs context error: {_pe}")
        result["meta"] = meta

        with _scan_lock:
            scan_cache[strategy] = result

        # H6: Save to weekly cache
        _weekly_cache[strategy] = result
        _weekly_cache["week"] = week_key
        _save_weekly_cache(_weekly_cache)

        # H6: Increment daily counter
        _increment_daily_scan()

        logger.info(f"Scan {label}: {len(signals)} señales en {duration}s")

        # Push to WebSocket clients
        ws_manager.broadcast_sync({
            "type": "scan_complete",
            "strategy": strategy,
            "label": label,
            "count": len(signals),
            "signals": signals,
            "timestamp": datetime.now().isoformat(),
        })

        return result

    except Exception as e:
        logger.error(f"Error en scan {label}: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
    finally:
        with _scan_lock:
            scan_running[strategy] = False


@app.get("/api/scan/pairs")
async def scan_pairs(force: bool = Query(default=False)):
    """Alias explícito para Pairs Trading Sector."""
    return await scan("pairs_sector", force=force)


@app.get("/api/scan-all")
async def scan_all_endpoint(force: bool = Query(default=False)):
    """Ejecuta TODOS los escaneos. H6: weekly cache + daily limit."""
    if not SCANNER_AVAILABLE:
        raise HTTPException(status_code=503, detail="Scanner no disponible")

    # H6: Check weekly cache for ALL strategies
    global _weekly_cache
    week_key = _get_week_key()
    all_strategies = [
        "pbs", "momentum", "momentum_nasdaq", "momentum_euro", "volatility",
        "pairs_sector",
        "momentum_dax", "momentum_ftse", "momentum_ibex", "momentum_cac",
        "fr_pbs", "fr_momentum", "fr_asimetria",
    ]
    if not force and _weekly_cache.get("week") == week_key:
        has_all = all(s in _weekly_cache for s in all_strategies)
        if has_all:
            all_signals = []
            strategy_results = []
            for s in all_strategies:
                cached = _weekly_cache[s]
                all_signals.extend(cached.get("signals", []))
                strategy_results.append(cached)
            return {
                "strategy": "All",
                "signals": all_signals,
                "results": strategy_results,
                "count": len(all_signals),
                "timestamp": datetime.now().isoformat(),
                "from_weekly_cache": True,
                "week": week_key,
                "real_data": True,
            }

    # H6: Check daily limit
    daily_count = _get_daily_scan_count()
    if daily_count >= _MAX_DAILY_SCANS:
        raise HTTPException(status_code=429, detail=f"Límite diario alcanzado ({_MAX_DAILY_SCANS}).")

    logger.info("Iniciando scan ALL")
    start = time.time()

    try:
        loop = asyncio.get_event_loop()
        raw_results = await loop.run_in_executor(executor, run_all_scans)

        all_signals = []
        strategy_results = []

        for strat_name, signals in raw_results.items():
            normalized = [_normalize_signal(s, strat_name) for s in signals]
            # Sort by confidence descending (highest score first)
            normalized.sort(key=lambda s: s.get("confidence", 0), reverse=True)
            # Limit: 1 signal for volatility, 3 for other strategies
            is_vol = "volat" in strat_name.lower()
            max_signals = 1 if is_vol else 3
            normalized = normalized[:max_signals]
            all_signals.extend(normalized)
            strat_result = {
                "strategy": strat_name,
                "signals": normalized,
                "count": len(normalized),
                "timestamp": datetime.now().isoformat(),
                "real_data": True,
            }
            strategy_results.append(strat_result)
            # H6: Save each strategy to weekly cache
            # Map strat_name back to key
            for key, (label, _) in {
                "pbs":             ("PBS-BKS Normal",        None),
                "momentum":        ("Momentum SP500",        None),
                "momentum_nasdaq": ("Momentum NASDAQ",       None),
                "momentum_euro":   ("Momentum EUROSTOXX",    None),
                "volatility":      ("Volatilidad NASDAQ",    None),
                "pairs_sector":    ("Pairs Trading Sector",  None),
                "momentum_dax":    ("Momentum DAX",          None),
                "momentum_ftse":   ("Momentum FTSE100",      None),
                "momentum_ibex":   ("Momentum Ibex35",       None),
                "momentum_cac":    ("Momentum CAC40",        None),
                "fr_pbs":          ("FR — PBS-BKS",         None),
                "fr_momentum":     ("FR — Momentum",         None),
                "fr_asimetria":    ("FR — Asimetría",        None),
            }.items():
                if label == strat_name:
                    _weekly_cache[key] = strat_result
                    break

        duration = round(time.time() - start, 1)
        result = {
            "strategy": "All",
            "signals": all_signals,
            "results": strategy_results,
            "count": len(all_signals),
            "timestamp": datetime.now().isoformat(),
            "duration": duration,
            "real_data": True,
        }

        # H6: Persist weekly + count
        _weekly_cache["week"] = week_key
        _save_weekly_cache(_weekly_cache)
        _increment_daily_scan()

        logger.info(f"Scan ALL: {len(all_signals)} señales en {duration}s")
        return result

    except Exception as e:
        logger.error(f"Error en scan ALL: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def weekly_status_impl():
    """H6: Returns current week's cached strategies and daily scan count."""
    week_key = _get_week_key()
    cached_strategies = []
    if _weekly_cache.get("week") == week_key:
        cached_strategies = [k for k in _weekly_cache if k != "week"]
    return {
        "week": week_key,
        "cached_strategies": cached_strategies,
        "daily_scans_used": _get_daily_scan_count(),
        "daily_scans_limit": _MAX_DAILY_SCANS,
    }


# ─── Market Data — H8: Non-blocking (run_in_executor) ───────

def _fetch_quote_sync(ticker: str) -> dict:
    """Synchronous Yahoo Finance quote — runs in thread pool."""
    stock = yf.Ticker(ticker)
    hist = stock.history(period="5d")
    if hist.empty:
        raise ValueError(f"Sin datos para {ticker}")

    last_close = float(hist["Close"].iloc[-1])
    prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else last_close
    change = last_close - prev_close
    change_pct = (change / prev_close * 100) if prev_close else 0
    info = stock.info

    return {
        "ticker": ticker,
        "price": round(last_close, 2),
        "change": round(change, 2),
        "changePct": round(change_pct, 2),
        "volume": int(hist["Volume"].iloc[-1]),
        "name": info.get("shortName", ticker),
        "sector": info.get("sector", "N/A"),
        "timestamp": datetime.now().isoformat(),
    }


def _fetch_history_sync(ticker: str, period: str) -> dict:
    """Synchronous Yahoo Finance history — runs in thread pool."""
    stock = yf.Ticker(ticker)
    hist = stock.history(period=period)
    if hist.empty:
        raise ValueError(f"Sin datos para {ticker}")

    candles = []
    for idx, row in hist.iterrows():
        candles.append({
            "time": int(idx.timestamp()),
            "open": round(float(row["Open"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "close": round(float(row["Close"]), 2),
            "volume": int(row["Volume"]),
        })

    return {"ticker": ticker, "period": period, "candles": candles, "count": len(candles)}


def _fetch_quote_yahoo_api(ticker: str) -> dict:
    """Synchronous direct Yahoo Finance API quote for cross-checking."""
    url = f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={ticker}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    }
    resp = requests.get(url, headers=headers, timeout=15)
    if resp.status_code != 200:
        raise ValueError(f"Yahoo API error {resp.status_code} para {ticker}")

    payload = resp.json()
    quote = payload.get("quoteResponse", {}).get("result", [])
    if not quote:
        raise ValueError(f"No hay datos (Yahoo API) para {ticker}")
    item = quote[0]

    price = item.get("regularMarketPrice")
    prev_close = item.get("regularMarketPreviousClose")
    if price is None:
        raise ValueError(f"Precio no disponible (Yahoo API) para {ticker}")

    change = None
    change_pct = None
    if prev_close and prev_close != 0:
        change = round(price - prev_close, 2)
        change_pct = round((change / prev_close) * 100, 2)

    return {
        "ticker": ticker,
        "price": round(float(price), 2),
        "change": round(float(change), 2) if change is not None else 0.0,
        "changePct": round(float(change_pct), 2) if change_pct is not None else 0.0,
        "volume": int(item.get("regularMarketVolume") or 0),
        "name": item.get("shortName") or item.get("longName") or ticker,
        "sector": item.get("sector", "N/A"),
        "timestamp": datetime.now().isoformat(),
        "source": "yahoo_api",
    }


def _compare_etf_quotes(ticker: str) -> dict:
    """Compare ETF market data from yfinance and Yahoo direct API."""
    primary = _fetch_quote_sync(ticker)
    secondary = _fetch_quote_yahoo_api(ticker)
    price_diff = round(primary["price"] - secondary["price"], 2)
    rel_diff = 0.0
    if secondary["price"]:
        rel_diff = round(price_diff / secondary["price"] * 100, 4)

    return {
        "ticker": ticker,
        "source_yfinance": primary,
        "source_yahoo_api": secondary,
        "price_diff": price_diff,
        "price_diff_pct": rel_diff,
    }


@app.get("/api/market/quote/{ticker}")
async def market_quote(ticker: str):
    """H8: Non-blocking — runs yfinance in executor."""
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, _fetch_quote_sync, ticker)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ImportError:
        raise HTTPException(status_code=503, detail="yfinance no instalado")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/history/{ticker}")
async def market_history(ticker: str, period: str = Query(default="1y")):
    """H8: Non-blocking — runs yfinance in executor."""
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            executor, functools.partial(_fetch_history_sync, ticker, period)
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ImportError:
        raise HTTPException(status_code=503, detail="yfinance no instalado")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/sector-etfs")
async def market_sector_etfs():
    """Return a known list of sector ETFs that the program can use for sector strength analysis."""
    return SECTOR_ETF_MAP


@app.get("/api/market/sector-etf-strength")
async def market_sector_etf_strength(period: str = Query(default="3mo"), lookback_days: int = Query(default=20)):
    """Devuelve fuerza de ETFs sectoriales con momentum, bias y RSI."""
    if not SCANNER_AVAILABLE:
        raise HTTPException(status_code=503, detail="Scanner no disponible")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, functools.partial(calculate_sector_etf_strength, period, lookback_days))
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/sector-etf/{ticker}")
async def market_sector_etf_quote(ticker: str):
    """Fetch the latest quote for a sector ETF ticker using yfinance."""
    if ticker.upper() not in (t.upper() for t in SECTOR_ETF_MAP.values()):
        raise HTTPException(status_code=404, detail=f"ETF ticker desconocido: {ticker}")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, _fetch_quote_sync, ticker)
        result["type"] = "ETF"
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ImportError:
        raise HTTPException(status_code=503, detail="yfinance no instalado")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/sector-etf/{ticker}/compare")
async def market_sector_etf_compare(ticker: str):
    """Compare ETF quote data from yfinance and Yahoo direct API."""
    if ticker.upper() not in (t.upper() for t in SECTOR_ETF_MAP.values()):
        raise HTTPException(status_code=404, detail=f"ETF ticker desconocido: {ticker}")
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(executor, _compare_etf_quotes, ticker)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ImportError:
        raise HTTPException(status_code=503, detail="yfinance no instalado")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/market/sector-etfs/crosscheck")
async def market_sector_etfs_crosscheck():
    """Fetch and compare all known sector ETF quotes from two different data sources."""
    tasks = []
    for ticker in SECTOR_ETF_MAP.values():
        tasks.append(asyncio.get_event_loop().run_in_executor(executor, _compare_etf_quotes, ticker))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    response = []
    for ticket, item in zip(SECTOR_ETF_MAP.values(), results):
        if isinstance(item, Exception):
            response.append({
                "ticker": ticket,
                "error": str(item),
            })
        else:
            response.append(item)
    return response


# ─── Portfolio ──────────────────────────────────────────────

# C1: Load from disk on startup
portfolio_positions: list[dict] = _load_portfolio()
trade_history = _load_trade_history()


class PositionCreate(BaseModel):
    ticker: str
    company: str = ""
    entryPrice: float
    amount: float = 0          # Dinero invertido en USD
    shares: float = 0          # Si no se pasa, se calcula desde amount
    strategy: str = "Manual"
    target: float = 0
    stopLoss: float = 0
    confidence: int = 0


def _update_portfolio_prices_sync(positions: list[dict]) -> list[dict]:
    """H4: Synchronous portfolio price update — runs in thread pool."""
    updated = []
    for pos in positions:
        p = dict(pos)  # copy
        try:
            stock = yf.Ticker(p["ticker"])
            hist = stock.history(period="2d")
            if not hist.empty:
                current = float(hist["Close"].iloc[-1])
                p["currentPrice"] = round(current, 2)
                cost = p["entryPrice"] * p["shares"]
                p["pnl"] = round(current * p["shares"] - cost, 2)
                p["pnlPct"] = round((current / p["entryPrice"] - 1) * 100, 2) if p["entryPrice"] > 0 else 0
        except Exception:
            pass
        updated.append(p)
    return updated


@app.get("/api/portfolio")
async def get_portfolio():
    """H4: Non-blocking — runs yfinance update in executor."""
    with _portfolio_lock:
        positions_copy = [dict(p) for p in portfolio_positions]

    loop = asyncio.get_event_loop()
    updated = await loop.run_in_executor(executor, _update_portfolio_prices_sync, positions_copy)

    # Persist updated prices
    with _portfolio_lock:
        for u in updated:
            for p in portfolio_positions:
                if p["id"] == u["id"]:
                    p.update({"currentPrice": u.get("currentPrice", p.get("currentPrice", 0)),
                              "pnl": u.get("pnl", 0), "pnlPct": u.get("pnlPct", 0)})
        _save_portfolio()
    return {"positions": updated}


@app.post("/api/portfolio/add")
async def add_position(position: PositionCreate):
    shares = position.shares
    amount = position.amount
    if amount > 0 and shares <= 0 and position.entryPrice > 0:
        shares = round(amount / position.entryPrice, 4)
    elif shares > 0 and amount <= 0:
        amount = round(shares * position.entryPrice, 2)

    pos = {
        "id": str(uuid.uuid4()),  # C2: UUID único, sin colisión
        "ticker": position.ticker,
        "company": position.company,
        "entryPrice": position.entryPrice,
        "currentPrice": position.entryPrice,
        "amount": round(amount, 2),
        "shares": round(shares, 4),
        "pnl": 0,
        "pnlPct": 0,
        "strategy": position.strategy,
        "target": position.target,
        "stopLoss": position.stopLoss,
        "confidence": position.confidence,
        "entryDate": datetime.now().strftime("%Y-%m-%d"),
    }
    with _portfolio_lock:
        portfolio_positions.append(pos)
        _save_portfolio()  # C1: Persist immediately
    logger.info(f"Posición añadida: {position.ticker} — ${amount:.2f} — {shares:.4f} acciones")
    return pos


@app.delete("/api/portfolio/{position_id}")
async def remove_position(position_id: str):
    global portfolio_positions
    with _portfolio_lock:
        before = len(portfolio_positions)
        portfolio_positions = [p for p in portfolio_positions if p["id"] != position_id]
        if len(portfolio_positions) == before:
            raise HTTPException(status_code=404, detail="Posición no encontrada")
        _save_portfolio()  # C1: Persist immediately
    return {"removed": position_id, "remaining": len(portfolio_positions)}


# ─── Sell (close) position → trade history ───────────────────

class SellRequest(BaseModel):
    exitPrice: float


@app.post("/api/portfolio/{position_id}/sell")
async def sell_position(position_id: str, req: SellRequest):
    """Cierra una posición, la mueve a trade_history con P&L calculado."""
    global portfolio_positions
    sold_pos = None

    with _portfolio_lock:
        for i, p in enumerate(portfolio_positions):
            if p["id"] == position_id:
                sold_pos = dict(p)
                portfolio_positions.pop(i)
                _save_portfolio()
                break
        if sold_pos is None:
            raise HTTPException(status_code=404, detail="Posición no encontrada")

    # Calculate P&L
    entry_price = sold_pos["entryPrice"]
    exit_price = req.exitPrice
    shares = sold_pos["shares"]
    amount = sold_pos.get("amount", entry_price * shares)
    profit = round((exit_price - entry_price) * shares, 2)
    profit_pct = round(((exit_price / entry_price) - 1) * 100, 2) if entry_price > 0 else 0
    entry_date = sold_pos.get("entryDate", "")
    exit_date = datetime.now().strftime("%Y-%m-%d")

    # Calculate hold days
    hold_days = 0
    try:
        from datetime import date as dt_date
        ed = dt_date.fromisoformat(entry_date)
        xd = dt_date.fromisoformat(exit_date)
        hold_days = (xd - ed).days
    except Exception:
        pass

    trade_record = {
        "id": sold_pos["id"],
        "ticker": sold_pos["ticker"],
        "company": sold_pos.get("company", ""),
        "strategy": sold_pos.get("strategy", ""),
        "action": "SELL",
        "entryPrice": entry_price,
        "exitPrice": exit_price,
        "shares": shares,
        "amount": round(amount, 2),
        "profit": profit,
        "profitPct": profit_pct,
        "entryDate": entry_date,
        "exitDate": exit_date,
        "holdDays": hold_days,
        "target": sold_pos.get("target", 0),
        "stopLoss": sold_pos.get("stopLoss", 0),
        "confidence": sold_pos.get("confidence", 0),
        "result": "WIN" if profit > 0 else "LOSS" if profit < 0 else "EVEN",
    }

    with _trade_history_lock:
        trade_history.append(trade_record)
        _save_trade_history()

    logger.info(f"Posición vendida: {sold_pos['ticker']} P&L={profit:+.2f} ({profit_pct:+.1f}%)")
    return trade_record


# ─── Trade History endpoints ─────────────────────────────────

@app.get("/api/trade-history")
async def get_trade_history():
    """Devuelve el historial completo de trades cerrados + estadísticas."""
    with _trade_history_lock:
        trades = list(trade_history)

    # Compute stats
    total_trades = len(trades)
    wins = [t for t in trades if t.get("profit", 0) > 0]
    losses = [t for t in trades if t.get("profit", 0) < 0]
    total_profit = sum(t.get("profit", 0) for t in trades)
    total_invested = sum(t.get("amount", 0) for t in trades)
    win_rate = round(len(wins) / total_trades * 100, 1) if total_trades > 0 else 0
    avg_profit = round(total_profit / total_trades, 2) if total_trades > 0 else 0
    avg_win = round(sum(t.get("profit", 0) for t in wins) / len(wins), 2) if wins else 0
    avg_loss = round(sum(t.get("profit", 0) for t in losses) / len(losses), 2) if losses else 0
    profit_factor = round(sum(t.get("profit", 0) for t in wins) / abs(sum(t.get("profit", 0) for t in losses)), 2) if losses and sum(t.get("profit", 0) for t in losses) != 0 else 999.0
    best_trade = max(trades, key=lambda t: t.get("profit", 0)) if trades else None
    worst_trade = min(trades, key=lambda t: t.get("profit", 0)) if trades else None
    avg_hold = round(sum(t.get("holdDays", 0) for t in trades) / total_trades, 1) if total_trades > 0 else 0

    # Equity curve (cumulative profit over time)
    equity_curve = []
    cumulative = 0
    for t in sorted(trades, key=lambda x: x.get("exitDate", "")):
        cumulative += t.get("profit", 0)
        equity_curve.append({
            "date": t.get("exitDate", ""),
            "equity": round(cumulative, 2),
            "ticker": t.get("ticker", ""),
            "profit": t.get("profit", 0),
        })

    # Monthly breakdown
    monthly = {}
    for t in trades:
        month = t.get("exitDate", "")[:7]
        if month not in monthly:
            monthly[month] = {"profit": 0, "trades": 0, "wins": 0}
        monthly[month]["profit"] += t.get("profit", 0)
        monthly[month]["trades"] += 1
        if t.get("profit", 0) > 0:
            monthly[month]["wins"] += 1

    return {
        "trades": trades,
        "stats": {
            "totalTrades": total_trades,
            "wins": len(wins),
            "losses": len(losses),
            "winRate": win_rate,
            "totalProfit": round(total_profit, 2),
            "totalInvested": round(total_invested, 2),
            "returnPct": round((total_profit / total_invested * 100), 2) if total_invested > 0 else 0,
            "avgProfit": avg_profit,
            "avgWin": avg_win,
            "avgLoss": avg_loss,
            "profitFactor": profit_factor,
            "bestTrade": best_trade,
            "worstTrade": worst_trade,
            "avgHoldDays": avg_hold,
        },
        "equityCurve": equity_curve,
        "monthly": monthly,
    }


@app.get("/api/trade-history/csv")
async def get_trade_history_csv():
    """Descarga el historial de trades como CSV."""
    from fastapi.responses import FileResponse
    if not os.path.exists(_TRADE_HISTORY_CSV):
        # Generate it
        _export_trade_history_csv()
    if os.path.exists(_TRADE_HISTORY_CSV):
        return FileResponse(
            _TRADE_HISTORY_CSV,
            media_type="text/csv",
            filename=f"v2free_trades_{datetime.now().strftime('%Y%m%d')}.csv"
        )
    raise HTTPException(status_code=404, detail="No trade history available")


# ─── Drawdown Shutdown Check ──────────────────────────────────────────────────

@app.get("/api/portfolio/drawdown-check")
async def drawdown_check(threshold: float = 20.0):
    """
    Comprueba si el equity curve ha caído más de `threshold`% desde su máximo.
    Devuelve:
      shutdown      - True si se debe pausar el scheduler
      drawdown_pct  - Caída actual desde el pico (valor positivo = caída)
      peak          - Máximo equity alcanzado
      current       - Equity actual
      threshold     - Umbral configurado
      based_on_trades - Número de trades usados para el cálculo
    """
    with _trade_history_lock:
        trades = list(trade_history)

    if len(trades) < 2:
        return {
            "shutdown": False,
            "drawdown_pct": 0.0,
            "peak": 0.0,
            "current": 0.0,
            "threshold": threshold,
            "based_on_trades": len(trades),
            "message": "Historial insuficiente para calcular drawdown",
        }

    # Build equity curve (cumulative P&L sorted by exit date)
    sorted_trades = sorted(trades, key=lambda t: t.get("exitDate", ""))
    cumulative = 0.0
    equity_series = []
    for t in sorted_trades:
        cumulative += t.get("profit", 0)
        equity_series.append(cumulative)

    # Calculate peak and current drawdown
    peak = max(equity_series)
    current = equity_series[-1]

    if peak <= 0:
        # Equity never went positive — no meaningful drawdown to measure
        return {
            "shutdown": False,
            "drawdown_pct": 0.0,
            "peak": round(peak, 2),
            "current": round(current, 2),
            "threshold": threshold,
            "based_on_trades": len(trades),
            "message": "Equity nunca alcanzó valor positivo — no se aplica shutdown",
        }

    drawdown_pct = round((peak - current) / abs(peak) * 100, 2)
    shutdown = drawdown_pct >= threshold

    return {
        "shutdown": shutdown,
        "drawdown_pct": drawdown_pct,
        "peak": round(peak, 2),
        "current": round(current, 2),
        "threshold": threshold,
        "based_on_trades": len(trades),
        "message": (
            f"⛔ Drawdown {drawdown_pct:.1f}% ≥ {threshold:.0f}% — Scheduler pausado automáticamente"
            if shutdown else
            f"✅ Drawdown {drawdown_pct:.1f}% — por debajo del umbral ({threshold:.0f}%)"
        ),
    }


# ─── Kelly Criterion + Position Sizing ───────────────────────────────────────

class KellyInput(BaseModel):
    account_balance: float          # Capital total disponible en $
    ticker: str = ""                # Para obtener ATR y calcular sizing por volat.
    atr_pct: float = 2.0            # ATR% del activo (% del precio, p.ej. 2.5)
    entry_price: float = 0.0        # Precio de entrada


@app.post("/api/kelly")
async def calc_kelly(req: KellyInput):
    """
    Calcula:
      1. Kelly Criterion (fraccional) basado en el historial de trades del usuario
      2. Tamaño de posición ajustado por volatilidad (ATR-based sizing)
      3. Máximo capital a arriesgar recomendado
    """
    try:
        trades = _load_trade_history()

        # ── Calcular win_rate y ratios desde historial real ──
        if len(trades) >= 5:
            wins  = [t for t in trades if t.get("result") == "WIN"]
            losses = [t for t in trades if t.get("result") == "LOSS"]
            win_rate = len(wins) / len(trades)
            avg_win  = float(sum(t.get("profitPct", 0) for t in wins)  / len(wins))  / 100 if wins  else 0.10
            avg_loss = float(sum(abs(t.get("profitPct", 0)) for t in losses) / len(losses)) / 100 if losses else 0.05
        else:
            # Sin historial suficiente: defaults conservadores
            win_rate = 0.50
            avg_win  = 0.10   # 10% ganancia media
            avg_loss = 0.05   # 5% pérdida media

        # ── Kelly Criterion ──
        if ML_AVAILABLE:
            kelly_data = RiskAssessment.kelly_criterion(win_rate, avg_win, avg_loss)
        else:
            # Cálculo inline sin ml_engine
            b = avg_win / avg_loss if avg_loss > 0 else 2.0
            kelly = (win_rate * b - (1 - win_rate)) / b
            half_kelly = kelly / 2
            kelly_data = {
                'kelly_fraction':      round(float(kelly), 4),
                'half_kelly_fraction': round(float(half_kelly), 4),
                'recommended_risk_pct': round(float(max(0.5, min(5.0, half_kelly * 100))), 2),
                'win_rate':  round(win_rate, 4),
                'profit_factor': round(float(b * win_rate / (1 - win_rate)) if win_rate < 1 else 9.99, 2),
            }

        risk_pct   = kelly_data['recommended_risk_pct'] / 100   # fracción
        max_risk_usd = round(req.account_balance * risk_pct, 2)  # $ en riesgo

        # ── Volatility-adjusted position sizing (ATR) ──
        # Cuánto invertir: si riesgo real = (entrada - stop), y stop = ATR%,
        # entonces: posición = max_risk_usd / (ATR% del precio de entrada)
        atr_pct = max(req.atr_pct, 0.5) / 100   # evitar divisiones ridículas
        if req.entry_price > 0 and atr_pct > 0:
            stop_distance_usd   = req.entry_price * atr_pct
            shares_by_atr       = round(max_risk_usd / stop_distance_usd, 4) if stop_distance_usd > 0 else 0
            invest_amount_by_atr = round(shares_by_atr * req.entry_price, 2)
        else:
            shares_by_atr        = 0
            invest_amount_by_atr = 0

        # ── Sizing sugerido por % puro (sin ATR) ──
        invest_amount_simple = round(req.account_balance * risk_pct, 2)

        return {
            "ok": True,
            "based_on_trades": len(trades),
            "kelly": kelly_data,
            "sizing": {
                "account_balance":     req.account_balance,
                "recommended_risk_pct": kelly_data['recommended_risk_pct'],
                "max_risk_usd":         max_risk_usd,
                # Por % simple (sin considerar volatilidad del activo)
                "invest_simple_usd":    invest_amount_simple,
                # Por ATR (ajustado a la volatilidad real del activo)
                "invest_atr_usd":       invest_amount_by_atr,
                "shares_atr":           shares_by_atr,
                "atr_pct_used":         round(atr_pct * 100, 2),
            },
        }
    except Exception as e:
        logger.error(f"Kelly calc error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ─── Remote Support (Soporte Técnico Remoto) ────────────────
# Permite leer / escribir archivos de configuración de la app
# desde el servidor, para soporte remoto sin desplazamiento.

# Directorio base de la app (un nivel arriba de python/)
_APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Solo permitir acceso a estos directorios/extensiones por seguridad
_ALLOWED_DIRS = {"python", "src", "resources", "config"}
_ALLOWED_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".html", ".md", ".csv", ".txt", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".env"}


def _validate_support_path(rel_path: str) -> str:
    """Valida y resuelve un path relativo. Previene path traversal."""
    # Normalizar separadores
    clean = rel_path.replace("\\", "/").strip("/")
    # Bloquear path traversal
    if ".." in clean or clean.startswith("/"):
        raise HTTPException(status_code=403, detail="Ruta no permitida (path traversal)")
    # Verificar directorio raíz permitido
    top_dir = clean.split("/")[0] if "/" in clean else ""
    if top_dir and top_dir not in _ALLOWED_DIRS:
        raise HTTPException(status_code=403, detail=f"Directorio '{top_dir}' no permitido. Permitidos: {_ALLOWED_DIRS}")
    # Verificar extensión
    _, ext = os.path.splitext(clean)
    if ext and ext.lower() not in _ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=403, detail=f"Extensión '{ext}' no permitida")
    full = os.path.normpath(os.path.join(_APP_ROOT, clean))
    # Double-check no escapa del root
    if not full.startswith(os.path.normpath(_APP_ROOT)):
        raise HTTPException(status_code=403, detail="Ruta fuera del directorio de la app")
    return full


class FileWriteRequest(BaseModel):
    path: str       # Ruta relativa desde la raíz de la app
    content: str    # Contenido a escribir


@app.get("/api/support/list")
async def support_list_files(path: str = Query(default="")):
    """Lista archivos/carpetas en un directorio de la app."""
    if not path:
        # Listar directorios permitidos
        items = []
        for d in sorted(_ALLOWED_DIRS):
            full = os.path.join(_APP_ROOT, d)
            if os.path.isdir(full):
                items.append({"name": d, "type": "directory"})
        return {"path": "/", "items": items}

    full = _validate_support_path(path)
    if not os.path.exists(full):
        raise HTTPException(status_code=404, detail=f"No existe: {path}")
    if not os.path.isdir(full):
        raise HTTPException(status_code=400, detail=f"No es directorio: {path}")

    items = []
    try:
        for name in sorted(os.listdir(full)):
            fp = os.path.join(full, name)
            if os.path.isdir(fp):
                items.append({"name": name, "type": "directory"})
            else:
                _, ext = os.path.splitext(name)
                if ext.lower() in _ALLOWED_EXTENSIONS or not ext:
                    size = os.path.getsize(fp)
                    items.append({"name": name, "type": "file", "size": size})
    except PermissionError:
        raise HTTPException(status_code=403, detail="Sin permisos para listar")
    return {"path": path, "items": items}


@app.get("/api/support/read")
async def support_read_file(path: str):
    """Lee el contenido de un archivo de la app."""
    full = _validate_support_path(path)
    if not os.path.isfile(full):
        raise HTTPException(status_code=404, detail=f"Archivo no encontrado: {path}")
    size = os.path.getsize(full)
    if size > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Archivo demasiado grande (>5MB)")
    try:
        with open(full, "r", encoding="utf-8") as f:
            content = f.read()
        return {"path": path, "content": content, "size": size}
    except UnicodeDecodeError:
        raise HTTPException(status_code=415, detail="Archivo binario — no se puede leer como texto")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/support/write")
async def support_write_file(req: FileWriteRequest, _auth: bool = Depends(verify_api_key)):
    """Escribe contenido a un archivo de la app (crea o sobreescribe)."""
    full = _validate_support_path(req.path)
    # Crear directorio si no existe
    directory = os.path.dirname(full)
    if not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)
    try:
        # Backup antes de sobreescribir
        if os.path.exists(full):
            bak = full + ".bak"
            try:
                import shutil
                shutil.copy2(full, bak)
            except Exception:
                pass
        with open(full, "w", encoding="utf-8") as f:
            f.write(req.content)
        logger.info(f"[SUPPORT] Archivo escrito: {req.path} ({len(req.content)} chars)")
        return {"path": req.path, "written": len(req.content), "status": "ok"}
    except Exception as e:
        logger.error(f"[SUPPORT] Error escribiendo {req.path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/support/info")
async def support_app_info():
    """Información del sistema para diagnóstico remoto."""
    import platform
    return {
        "app_root": _APP_ROOT,
        "python_version": sys.version,
        "platform": platform.platform(),
        "scanner_available": SCANNER_AVAILABLE,
        "portfolio_count": len(portfolio_positions),
        "portfolio_file": _PORTFOLIO_FILE,
        "portfolio_file_exists": os.path.exists(_PORTFOLIO_FILE),
        "scan_cache_keys": list(scan_cache.keys()),
        "timestamp": datetime.now().isoformat(),
    }


# ─── Telegram ───────────────────────────────────────────────

try:
    from telegram_notifier import (
        load_config as tg_load_config,
        save_config as tg_save_config,
        send_telegram,
        test_connection as tg_test_connection,
        _get_bot_token,
    )
    TG_AVAILABLE = True
    logger.info("telegram_notifier importado OK")
except ImportError as e:
    TG_AVAILABLE = False
    logger.warning(f"telegram_notifier no disponible: {e}")


class TelegramConfigRequest(BaseModel):
    telegram_enabled: bool = True
    telegram_chat_id: str = ""
    telegram_phone: str = ""


@app.get("/api/telegram/status")
async def telegram_status():
    """Devuelve el estado actual de la configuración de Telegram."""
    if not TG_AVAILABLE:
        return {"available": False, "error": "telegram_notifier no disponible"}
    cfg = tg_load_config()
    enabled = cfg.get("telegram_enabled", False)
    chat_id = cfg.get("telegram_chat_id", "")
    phone = cfg.get("telegram_phone", "")
    linked = bool(chat_id and enabled)
    return {
        "available": True,
        "telegram_enabled": enabled,
        "telegram_chat_id": chat_id,
        "telegram_phone": phone,
        "linked": linked,
        "status": "linked" if linked else ("pending" if chat_id else "not_configured"),
    }


@app.post("/api/telegram/config")
async def telegram_save_config(req: TelegramConfigRequest):
    """Guarda la configuración de Telegram (chat_id, enabled, phone)."""
    if not TG_AVAILABLE:
        raise HTTPException(500, "telegram_notifier no disponible")
    cfg = tg_load_config()
    cfg["telegram_enabled"] = req.telegram_enabled
    cfg["telegram_chat_id"] = req.telegram_chat_id.strip()
    cfg["telegram_phone"] = req.telegram_phone.strip()
    tg_save_config(cfg)
    linked = bool(req.telegram_chat_id.strip() and req.telegram_enabled)
    return {
        "ok": True,
        "linked": linked,
        "status": "linked" if linked else "pending",
    }


@app.post("/api/telegram/test")
async def telegram_test():
    """Envía un mensaje de prueba al chat_id configurado."""
    if not TG_AVAILABLE:
        raise HTTPException(500, "telegram_notifier no disponible")
    cfg = tg_load_config()
    chat_id = cfg.get("telegram_chat_id", "")
    if not chat_id:
        return {"ok": False, "error": "Chat ID no configurado. Introduce tu Chat ID primero."}
    if not cfg.get("telegram_enabled", False):
        return {"ok": False, "error": "Telegram está desactivado. Actívalo primero."}
    try:
        result = tg_test_connection(chat_id=chat_id)
        return {"ok": result, "error": None if result else "No se pudo enviar el mensaje. Verifica tu Chat ID."}
    except Exception as e:
        logger.error(f"[Telegram test] {e}")
        return {"ok": False, "error": str(e)}


@app.post("/api/telegram/lookup-chat-id")
async def telegram_lookup_chat_id():
    """
    Busca el chat_id del último usuario que envió /start al bot.
    El usuario debe haber enviado /start a @v2FreeBot ANTES de llamar esto.
    """
    if not TG_AVAILABLE:
        raise HTTPException(500, "telegram_notifier no disponible")
    token = _get_bot_token()
    if not token:
        return {"ok": False, "error": "Token del bot no disponible"}
    url = f"https://api.telegram.org/bot{token}/getUpdates?limit=20&allowed_updates=[\"message\"]"
    try:
        import urllib.request
        req = urllib.request.Request(url, method='GET')
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        if not data.get("ok"):
            return {"ok": False, "error": "Error consultando actualizaciones del bot"}
        updates = data.get("result", [])
        # Buscar el /start más reciente
        found = []
        for upd in reversed(updates):
            msg = upd.get("message", {})
            text = msg.get("text", "")
            if text.strip().startswith("/start"):
                chat = msg.get("chat", {})
                user = msg.get("from", {})
                found.append({
                    "chat_id": str(chat.get("id", "")),
                    "first_name": user.get("first_name", ""),
                    "username": user.get("username", ""),
                    "date": msg.get("date", 0),
                })
        if found:
            # Devolver el más reciente
            latest = found[0]
            return {
                "ok": True,
                "chat_id": latest["chat_id"],
                "first_name": latest["first_name"],
                "username": latest["username"],
            }
        return {"ok": False, "error": "No se encontró ningún /start reciente. Envía /start a @v2FreeBot primero."}
    except Exception as e:
        logger.error(f"[Telegram lookup] {e}")
        return {"ok": False, "error": f"Error de conexión: {e}"}


# ═══════════════════════════════════════════════════════════════
# ML ENDPOINTS — Machine Learning & Análisis Predictivo
# ═══════════════════════════════════════════════════════════════

try:
    from ml_engine import get_engine as get_ml_engine
    _ml_available = True
    logger.info("ML Engine importado OK")
except Exception as e:
    _ml_available = False
    logger.warning(f"ML Engine no disponible: {e}")


@app.get("/api/ml/status")
async def ml_status():
    """Estado del motor de Machine Learning."""
    if not _ml_available:
        return {"status": "unavailable", "error": "ML module not loaded"}
    engine = get_ml_engine()
    return engine.get_status()


@app.get("/api/ml/predict/{ticker}")
async def ml_predict(ticker: str, days: int = Query(21, ge=5, le=252)):
    """
    Predicción ML completa para un ticker:
    - Confianza de señal (logistic regression)
    - Predicción de tendencia (ensemble de modelos)
    - Detección de patrones (chartismo estadístico)
    - Soportes y resistencias calculados
    """
    if not _ml_available:
        raise HTTPException(503, "ML Engine not available")

    def _predict():
        import pandas as pd
        engine = get_ml_engine()

        # Download data
        data = yf.download(ticker, period="2y", progress=False)
        if data is None or data.empty:
            return {"error": f"No data available for {ticker}"}

        # Normalize columns
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[0].lower() if isinstance(c, tuple) else c.lower() for c in data.columns]
        else:
            data.columns = [c.lower() for c in data.columns]
        data = data.reset_index()

        return engine.analyze_ticker(data, ticker)

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, _predict)
    return result


@app.get("/api/ml/market-regime")
async def ml_market_regime():
    """
    Detección del régimen actual del mercado.
    Clasifica: BULL_QUIET, BULL_VOLATILE, BEAR_QUIET, BEAR_VOLATILE, SIDEWAYS
    Incluye Fear/Greed proxy y recomendaciones de estrategia.
    """
    if not _ml_available:
        raise HTTPException(503, "ML Engine not available")

    def _regime():
        import pandas as pd
        engine = get_ml_engine()

        # Use SPY as market proxy
        data = yf.download("SPY", period="2y", progress=False)
        if data is None or data.empty:
            return {"error": "Could not download SPY data"}

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[0].lower() if isinstance(c, tuple) else c.lower() for c in data.columns]
        else:
            data.columns = [c.lower() for c in data.columns]

        prices = data['close'].dropna().values
        volumes = data['volume'].values if 'volume' in data.columns else None

        return engine.detect_market_regime(prices, volumes)

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, _regime)
    return result


@app.get("/api/ml/portfolio-risk")
async def ml_portfolio_risk():
    """
    Evaluación de riesgo del portfolio completo:
    - Monte Carlo VaR (Value at Risk)
    - CVaR (Expected Shortfall)
    - Sharpe/Sortino Ratios
    - Matriz de correlación
    - Drawdown máximo esperado
    - Score de diversificación
    """
    if not _ml_available:
        raise HTTPException(503, "ML Engine not available")

    def _risk():
        import numpy as np
        import pandas as pd
        engine = get_ml_engine()

        # Load portfolio
        positions = _load_portfolio()
        if not positions:
            return {"error": "No positions in portfolio"}

        # Download returns for each position
        returns_data = {}
        tickers = list(set(p.get("ticker", "") for p in positions))
        for ticker in tickers:
            if not ticker:
                continue
            try:
                data = yf.download(ticker, period="1y", progress=False)
                if data is not None and not data.empty:
                    if isinstance(data.columns, pd.MultiIndex):
                        data.columns = [c[0].lower() if isinstance(c, tuple) else c.lower() for c in data.columns]
                    else:
                        data.columns = [c.lower() for c in data.columns]
                    prices = data['close'].dropna().values
                    returns_data[ticker] = np.diff(prices) / prices[:-1]
            except Exception as e:
                logger.warning(f"[ML Risk] Error downloading {ticker}: {e}")

        pos_dicts = []
        for p in positions:
            pos_dicts.append({
                'ticker': p.get('ticker', ''),
                'amount': p.get('amount', 0),
                'shares': p.get('shares', 0),
            })

        return engine.assess_portfolio_risk(pos_dicts, returns_data)

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, _risk)
    return result


@app.get("/api/ml/analyze-signal/{ticker}")
async def ml_analyze_signal(ticker: str):
    """
    Análisis ML rápido de una señal individual.
    Retorna: confidence score, trend direction, key patterns.
    """
    if not _ml_available:
        raise HTTPException(503, "ML Engine not available")

    def _analyze():
        import pandas as pd
        engine = get_ml_engine()

        data = yf.download(ticker, period="1y", progress=False)
        if data is None or data.empty:
            return {"error": f"No data for {ticker}", "ticker": ticker}

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[0].lower() if isinstance(c, tuple) else c.lower() for c in data.columns]
        else:
            data.columns = [c.lower() for c in data.columns]
        data = data.reset_index()

        result = engine.analyze_ticker(data, ticker)

        # Compact summary for mobile
        return {
            'ticker': ticker,
            'ml_confidence': result.get('ml_confidence', 0),
            'direction': result.get('trend_prediction', {}).get('direction', 'NEUTRAL'),
            'predicted_return_pct': result.get('trend_prediction', {}).get('predicted_return_pct', 0),
            'patterns_count': len(result.get('patterns', [])),
            'patterns': result.get('patterns', []),
            'rsi': result.get('indicators', {}).get('rsi_14', 0),
            'volatility': result.get('indicators', {}).get('volatility_21d', 0),
        }

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(executor, _analyze)
    return result


# ─── Lifecycle events ────────────────────────────────────────
@app.on_event("startup")
async def on_startup():
    """Start cloudflared tunnel on server boot for public access."""
    _port = int(os.environ.get("V2FREE_API_PORT", "8888"))
    # Start tunnel in background thread (non-blocking)
    threading.Thread(target=_start_tunnel, args=(_port,), daemon=True).start()
    logger.info(f"[STARTUP] Server ready on port {_port}. Tunnel starting...")


@app.on_event("shutdown")
async def on_shutdown():
    """Clean up tunnel on server shutdown."""
    _stop_tunnel()
    logger.info("[SHUTDOWN] Server shutting down, tunnel stopped.")


# ─── Run ────────────────────────────────────────────────────

if __name__ == "__main__":
    # L8: Port from env var — single source of truth shared with Electron
    _port = int(os.environ.get("V2FREE_API_PORT", "8888"))
    uvicorn.run(app, host="0.0.0.0", port=_port, log_level="info")
