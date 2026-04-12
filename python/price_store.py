"""
price_store.py — Almacén local de históricos de precios.

Storage  : price_data/<TICKER_SANITIZED>.parquet   (OHLCV diario)
Metadata : price_data/_metadata.json               (ticker → {start, end, rows, last_update})

API pública:
  load_ticker(ticker, period='2y', interval='1d', force_refresh=False) → DataFrame
  bulk_download(tickers, period='2y', workers=8, skip_fresh=True)      → dict[str, DataFrame]
  refresh(ticker, period='2y')                                         → DataFrame
  coverage()                                                           → DataFrame
  clear_cache(ticker=None)                                             → None
"""

import json
import re
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)

# ── Rutas ─────────────────────────────────────────────────────────────────────
_HERE       = Path(__file__).parent
_DATA_DIR   = _HERE / "price_data"
_META_FILE  = _DATA_DIR / "_metadata.json"
_DATA_DIR.mkdir(parents=True, exist_ok=True)

# ── Config ────────────────────────────────────────────────────────────────────
_STALE_HOURS     = 18    # datos frescos si última descarga < 18 h
_DEFAULT_PERIOD  = "2y"
_DEFAULT_INTERVAL = "1d"
_BATCH_SIZE      = 20    # tickers por llamada batch a yfinance (menor → menos rate-limit)


# ══════════════════════════════ helpers internos ══════════════════════════════

def _sanitize(ticker: str) -> str:
    """^GSPC → _GSPC,  BRK-B → BRK_B,  000300.SS → 000300_SS"""
    return re.sub(r"[^\w]", "_", ticker)


def _path(ticker: str) -> Path:
    return _DATA_DIR / f"{_sanitize(ticker)}.parquet"


def _load_meta() -> dict:
    try:
        if _META_FILE.exists():
            return json.loads(_META_FILE.read_text("utf-8"))
    except Exception:
        pass
    return {}


def _save_meta(meta: dict) -> None:
    try:
        _META_FILE.write_text(json.dumps(meta, indent=2, default=str), "utf-8")
    except Exception as e:
        log.warning(f"[price_store] no se pudo guardar metadata: {e}")


def _is_stale(entry: Optional[dict]) -> bool:
    if not entry:
        return True
    try:
        last = datetime.fromisoformat(entry["last_update"])
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - last).total_seconds() > _STALE_HOURS * 3600
    except Exception:
        return True


def _clean_df(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Normaliza DataFrame de yfinance a OHLCV con DatetimeIndex."""
    if df is None or df.empty:
        return pd.DataFrame()

    # Aplanar MultiIndex (ocurre en descarga batch)
    if isinstance(df.columns, pd.MultiIndex):
        if ticker in df.columns.get_level_values(1):
            df = df.xs(ticker, axis=1, level=1)
        else:
            df.columns = df.columns.droplevel(1)

    keep = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    df = df[keep].dropna(how="all").copy()
    df.index = pd.to_datetime(df.index)
    df.index.name = "Date"
    return df.sort_index()


def _persist(ticker: str, df: pd.DataFrame) -> None:
    if df.empty:
        return
    try:
        df.to_parquet(_path(ticker))
        meta = _load_meta()
        meta[ticker] = {
            "start":       str(df.index[0].date()),
            "end":         str(df.index[-1].date()),
            "rows":        len(df),
            "last_update": datetime.now(timezone.utc).isoformat(),
        }
        _save_meta(meta)
    except Exception as e:
        log.error(f"[price_store] error guardando {ticker}: {e}")


def _download_single(ticker: str, period: str, interval: str) -> pd.DataFrame:
    try:
        raw = yf.download(
            ticker, period=period, interval=interval,
            progress=False, auto_adjust=True, threads=False,
        )
        return _clean_df(raw, ticker)
    except Exception as e:
        log.debug(f"[price_store] fallo descarga {ticker}: {e}")
        return pd.DataFrame()


def _download_batch(tickers: List[str], period: str, interval: str) -> Dict[str, pd.DataFrame]:
    """Descarga varios tickers de una vez con yf.download (más eficiente)."""
    results: Dict[str, pd.DataFrame] = {t: pd.DataFrame() for t in tickers}
    if not tickers:
        return results
    try:
        raw = yf.download(
            tickers, period=period, interval=interval,
            progress=False, auto_adjust=True, group_by="ticker",
            threads=False,   # evitar doble-threading con executor externo
        )
        if raw is None or raw.empty:
            return results

        if len(tickers) == 1:
            results[tickers[0]] = _clean_df(raw, tickers[0])
        else:
            for t in tickers:
                try:
                    df = raw[t].copy() if t in raw else pd.DataFrame()
                    results[t] = _clean_df(df, t)
                except Exception:
                    pass
    except Exception as e:
        log.debug(f"[price_store] fallo batch {tickers[:3]}…: {e}")
        # fallback individual
        for t in tickers:
            results[t] = _download_single(t, period, interval)
    return results


# ══════════════════════════════ API pública ═══════════════════════════════════

def load_ticker(
    ticker: str,
    period: str = _DEFAULT_PERIOD,
    interval: str = _DEFAULT_INTERVAL,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    Devuelve DataFrame OHLCV para *ticker*.
    Lee de caché si está fresca; descarga de yfinance si no.
    """
    meta = _load_meta()
    p    = _path(ticker)

    if not force_refresh and p.exists() and not _is_stale(meta.get(ticker)):
        try:
            return pd.read_parquet(p)
        except Exception:
            pass  # caché corrupta → re-descarga

    log.debug(f"[price_store] descargando {ticker} (period={period})")
    df = _download_single(ticker, period, interval)

    if not df.empty:
        _persist(ticker, df)
    elif p.exists():
        try:
            return pd.read_parquet(p)  # usar caché aunque sea vieja
        except Exception:
            pass

    return df


def refresh(ticker: str, period: str = _DEFAULT_PERIOD) -> pd.DataFrame:
    """Fuerza re-descarga, ignorando la caché."""
    return load_ticker(ticker, period=period, force_refresh=True)


def bulk_download(
    tickers: List[str],
    period: str = _DEFAULT_PERIOD,
    interval: str = _DEFAULT_INTERVAL,
    workers: int = 8,
    skip_fresh: bool = True,
    on_progress: Optional[Callable] = None,
) -> Dict[str, pd.DataFrame]:
    """
    Descarga históricos para múltiples tickers en paralelo por lotes.

    Args:
        tickers     : Lista de tickers a descargar.
        period      : Período yfinance (2y, 1y, 6mo, 1y...).
        interval    : Intervalo (1d, 1wk...).
        workers     : Número de lotes paralelos.
        skip_fresh  : Si True, omite tickers con caché válida.
        on_progress : Callback opcional → on_progress(done, total, ticker).

    Returns:
        dict {ticker: DataFrame}  — DataFrame vacío si falló la descarga.
    """
    meta = _load_meta()

    pending = [
        t for t in tickers
        if not skip_fresh or _is_stale(meta.get(t)) or not _path(t).exists()
    ]

    log.info(
        f"[price_store] bulk_download: {len(pending)}/{len(tickers)} pendientes "
        f"(period={period}, workers={workers})"
    )

    # Dividir en lotes
    batches = [pending[i:i + _BATCH_SIZE] for i in range(0, len(pending), _BATCH_SIZE)]

    results: Dict[str, pd.DataFrame] = {}
    done = 0
    total = len(pending)

    def _process_batch(batch: List[str]) -> Dict[str, pd.DataFrame]:
        return _download_batch(batch, period, interval)

    import time as _time

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_process_batch, b): b for b in batches}
        for fut in as_completed(futures):
            batch_result = fut.result()
            for ticker, df in batch_result.items():
                if not df.empty:
                    _persist(ticker, df)
                results[ticker] = df
                done += 1
                if on_progress:
                    on_progress(done, total, ticker)
            _time.sleep(0.3)   # pausa breve entre lotes para evitar rate-limit

    # ── Retry individual para los que fallaron (rate-limit transitorio) ────
    failed = [t for t in pending if t in results and results[t].empty]
    if failed:
        log.info(f"[price_store] retry individual: {len(failed)} tickers fallados")
        retry_total = len(failed)
        for i, ticker in enumerate(failed):
            _time.sleep(0.6)   # pausa mayor para evitar ban
            df = _download_single(ticker, period, interval)
            if not df.empty:
                _persist(ticker, df)
                results[ticker] = df
            else:
                # Último intento: período más corto (5 años → 1 año) para tickers con historial limitado
                _time.sleep(0.8)
                df = _download_single(ticker, "1y", interval)
                if not df.empty:
                    _persist(ticker, df)
                    results[ticker] = df
            if on_progress:
                on_progress(done + i + 1, total + retry_total, ticker)

    # Añadir los que ya estaban en caché
    for t in tickers:
        if t not in results:
            p = _path(t)
            try:
                results[t] = pd.read_parquet(p) if p.exists() else pd.DataFrame()
            except Exception:
                results[t] = pd.DataFrame()

    return results


def coverage() -> pd.DataFrame:
    """
    Devuelve DataFrame con estado de la caché.
    Columnas: ticker, start, end, rows, last_update
    """
    meta = _load_meta()
    if not meta:
        return pd.DataFrame(columns=["ticker", "start", "end", "rows", "last_update"])

    rows = [
        {
            "ticker":      t,
            "start":       info.get("start", ""),
            "end":         info.get("end",   ""),
            "rows":        info.get("rows",  0),
            "last_update": info.get("last_update", ""),
        }
        for t, info in meta.items()
    ]
    return pd.DataFrame(rows).sort_values("ticker").reset_index(drop=True)


def clear_cache(ticker: Optional[str] = None) -> None:
    """
    Elimina caché local.
    Si ticker=None elimina todo; si se especifica, solo ese ticker.
    """
    if ticker is None:
        for f in _DATA_DIR.glob("*.parquet"):
            f.unlink(missing_ok=True)
        _META_FILE.write_text("{}", "utf-8")
        log.info("[price_store] caché completa eliminada")
    else:
        p = _path(ticker)
        if p.exists():
            p.unlink()
        meta = _load_meta()
        meta.pop(ticker, None)
        _save_meta(meta)
        log.info(f"[price_store] caché eliminada para {ticker}")
