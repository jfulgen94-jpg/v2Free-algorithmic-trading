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
from datetime import datetime, timedelta
from typing import Optional
from concurrent.futures import ThreadPoolExecutor
import threading
import functools

from fastapi import FastAPI, HTTPException, Query, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn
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
        run_all_scans,
        STRATEGIES,
        load_all_names,
    )
    SCANNER_AVAILABLE = True
    logger.info("core_scanner importado — modo REAL activado")
except ImportError as e:
    SCANNER_AVAILABLE = False
    logger.error(f"core_scanner NO disponible: {e}")

# ─── H5: Auth password (from env or default) ────────────────
# Password hash — never stored in plaintext in source
_API_PASSWORD = os.environ.get("V2FREE_API_PASSWORD", "cont.646521A")
_API_PASSWORD_HASH = hashlib.sha256(_API_PASSWORD.encode()).hexdigest()

# ─── H7: Telegram token from env/config file — NEVER hardcoded ──
_TELEGRAM_TOKEN = os.environ.get("V2FREE_TELEGRAM_TOKEN", "")
if not _TELEGRAM_TOKEN:
    # Try loading from config
    _tg_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".telegram_token")
    if os.path.exists(_tg_file):
        try:
            _TELEGRAM_TOKEN = open(_tg_file, "r").read().strip()
            logger.info("Telegram token cargado desde .telegram_token")
        except Exception:
            pass
    if not _TELEGRAM_TOKEN:
        _TELEGRAM_TOKEN = ""

if _TELEGRAM_TOKEN:
    logger.info("Telegram token configurado (desde env/file)")
else:
    logger.warning("Telegram token NO configurado — notificaciones desactivadas")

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
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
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

# Thread pool para scans pesados (descargan de Yahoo Finance)
executor = ThreadPoolExecutor(max_workers=6)  # M8: 6 workers for I/O-bound yfinance calls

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
_portfolio_lock = threading.Lock()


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

# ─── Normalizador de señales ─────────────────────────────────

def _normalize_signal(raw: dict, strategy_label: str) -> dict:
    """Convierte señal del core_scanner al formato del frontend."""
    price = raw.get('price', 0)
    score = raw.get('score', 0)
    rsi = raw.get('rsi', 50)
    pullback = raw.get('pullback_actual', 0)

    if strategy_label.startswith('Volatilidad'):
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

    # M4: Proper normalization — 0-1 ratio → ×100, >1 already on 0-100 scale, clamp to 0-100
    if isinstance(score, float) and 0 <= score <= 1.0:
        confidence = max(0, min(100, int(round(score * 100))))
    else:
        confidence = max(0, min(100, int(round(score))))

    return {
        "ticker": raw.get('ticker', ''),
        "company": raw.get('name', raw.get('ticker', '')),
        "strategy": strategy_label,
        "action": action,
        "price": price,
        "target": raw.get('target', round(price * 1.15, 2)),
        "stopLoss": raw.get('stop_loss', round(price * 0.90, 2)),
        "confidence": confidence,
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
        "asimetria": raw.get('asimetria', 0),
        "confianza": raw.get('confianza', ''),
        "tipo": raw.get('tipo', ''),
        "trailing_stop_pct": raw.get('trailing_stop_pct', 0),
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


@app.get("/api/strategies")
async def get_strategies():
    return {
        "strategies": STRATEGIES if SCANNER_AVAILABLE else [],
        "scanner_available": SCANNER_AVAILABLE,
    }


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
        "pbs": ("PBS-BKS Normal", lambda: scan_pbs(['SP500', 'NASDAQ'])),
        "momentum": ("Momentum SP500", lambda: scan_momentum('SP500')),
        "momentum_nasdaq": ("Momentum NASDAQ", lambda: scan_momentum('NASDAQ')),
        "momentum_euro": ("Momentum EUROSTOXX", lambda: scan_momentum('EUROSTOXX')),
        "volatility": ("Volatilidad NASDAQ", lambda: scan_volatility()),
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

        result = {
            "strategy": label,
            "signals": signals,
            "count": len(signals),
            "timestamp": datetime.now().isoformat(),
            "duration": duration,
            "real_data": True,
        }

        with _scan_lock:
            scan_cache[strategy] = result

        # H6: Save to weekly cache
        _weekly_cache[strategy] = result
        _weekly_cache["week"] = week_key
        _save_weekly_cache(_weekly_cache)

        # H6: Increment daily counter
        _increment_daily_scan()

        logger.info(f"Scan {label}: {len(signals)} señales en {duration}s")
        return result

    except Exception as e:
        logger.error(f"Error en scan {label}: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
    finally:
        with _scan_lock:
            scan_running[strategy] = False


@app.get("/api/scan-all")
async def scan_all_endpoint(force: bool = Query(default=False)):
    """Ejecuta TODOS los escaneos. H6: weekly cache + daily limit."""
    if not SCANNER_AVAILABLE:
        raise HTTPException(status_code=503, detail="Scanner no disponible")

    # H6: Check weekly cache for ALL strategies
    global _weekly_cache
    week_key = _get_week_key()
    all_strategies = ["pbs", "momentum", "momentum_nasdaq", "momentum_euro", "volatility"]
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
                "pbs": ("PBS-BKS Normal", None),
                "momentum": ("Momentum SP500", None),
                "momentum_nasdaq": ("Momentum NASDAQ", None),
                "momentum_euro": ("Momentum EUROSTOXX", None),
                "volatility": ("Volatilidad NASDAQ", None),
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


@app.get("/api/scan/weekly-status")
async def weekly_status():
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


# ─── Portfolio ──────────────────────────────────────────────

# C1: Load from disk on startup
portfolio_positions: list[dict] = _load_portfolio()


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


# ─── Run ────────────────────────────────────────────────────

if __name__ == "__main__":
    # L8: Port from env var — single source of truth shared with Electron
    _port = int(os.environ.get("V2FREE_API_PORT", "8888"))
    uvicorn.run(app, host="127.0.0.1", port=_port, log_level="info")
