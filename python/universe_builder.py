"""
universe_builder.py — Construye el universo de tickers para descarga de históricos.

Fuentes:
  Índices      : universe_indices.csv
  S&P 500      : TICKERS_SP500.csv
  NASDAQ 100   : TICKERS_NASDAQ100.csv
  EuroStoxx50  : TICKER_EUROSTOXX.csv     (tiene 2 filas de basura antes del header real)
  DAX          : dax_companies.csv
  CAC 40       : cac40_companies.csv
  FTSE 100     : ftse100_companies.csv
  IBEX 35      : ibex35_companies.csv
  Nikkei 225   : nikkei225_companies.csv
  FTSE MIB     : ftsemib_companies.csv
  CSI 300      : csi300_companies.csv
  Sector meta  : sector_metadata.csv
  ETF holdngs  : sector_holdings_clean/*.csv

API:
  build_universe()  → dict[categoría, list[str]]
  all_tickers()     → list[str]  (únicos, ordenados)
"""

import csv
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

log = logging.getLogger(__name__)

_HERE = Path(__file__).parent
_DATA = _HERE  # todos los CSV están en python/

# Patrón permisivo para tickers válidos de yfinance
# Acepta: AAPL, BRK-B, ADS.DE, ^GSPC, 000300.SS, TSM, etc.
_VALID_TICKER = re.compile(r"^[\w\.\^\-]{1,20}$")

# Tickers conocidos que no funcionan con yfinance (evitar timeout)
_BLACKLIST: set = {"N/A", "n/a", "-", ""}


def _is_valid_ticker(t: str) -> bool:
    if not t or t in _BLACKLIST:
        return False
    if not _VALID_TICKER.match(t.strip()):
        return False
    # Filtrar símbolos de otras bolsas con prefijo (ej. "TSX: AEM", "ASX: NST")
    if ":" in t or " " in t.strip():
        return False
    return True


def _clean(tickers: List[Optional[str]]) -> List[str]:
    seen, out = set(), []
    for t in tickers:
        if not t:
            continue
        t = str(t).strip()
        if _is_valid_ticker(t) and t not in seen:
            seen.add(t)
            out.append(t)
    return out


# ── Lectores por tipo de CSV ──────────────────────────────────────────────────

def _read_col(path: Path, col: str, skiprows: int = 0) -> List[str]:
    """Lee la columna *col* de un CSV estándar."""
    try:
        df = pd.read_csv(path, skiprows=skiprows, encoding="utf-8-sig",
                         on_bad_lines="skip", dtype=str)
        if col in df.columns:
            return df[col].dropna().tolist()
    except Exception as e:
        log.warning(f"[universe] {path.name}: {e}")
    return []


def _read_eurostoxx(path: Path) -> List[str]:
    """
    TICKER_EUROSTOXX.csv tiene filas de basura antes del header real.
    Busca la fila que contiene 'Ticker' como primera columna.
    """
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for i, line in enumerate(f):
                if line.strip().lower().startswith("ticker"):
                    break
            else:
                return []
        df = pd.read_csv(path, skiprows=i, encoding="utf-8-sig",
                         on_bad_lines="skip", dtype=str)
        tickers = df["Ticker"].dropna().tolist() if "Ticker" in df.columns else []
        return tickers
    except Exception as e:
        log.warning(f"[universe] TICKER_EUROSTOXX.csv: {e}")
    return []


def _read_sector_holdings(holdings_dir: Path) -> List[str]:
    """Lee todas las CSVs de ETF holdings. Columna 'Symbol'."""
    tickers: List[str] = []
    for csv_path in sorted(holdings_dir.glob("*.csv")):
        tickers += _read_col(csv_path, "Symbol")
    return tickers


# ── Constructor principal ─────────────────────────────────────────────────────

def build_universe() -> Dict[str, List[str]]:
    """
    Devuelve dict {categoría: [tickers]} tras leer todas las fuentes.
    Cada lista ya está deduplicada y validada.
    """
    universe: Dict[str, List[str]] = {}

    # --- Índices -------------------------------------------------------
    p = _DATA / "universe_indices.csv"
    if p.exists():
        universe["indices"] = _clean(_read_col(p, "ticker"))

    # --- S&P 500 -------------------------------------------------------
    p = _DATA / "TICKERS_SP500.csv"
    if p.exists():
        universe["sp500"] = _clean(_read_col(p, "Symbol"))

    # --- NASDAQ 100 ----------------------------------------------------
    p = _DATA / "TICKERS_NASDAQ100.csv"
    if p.exists():
        universe["nasdaq100"] = _clean(_read_col(p, "Ticker"))

    # --- EuroStoxx 50 --------------------------------------------------
    p = _DATA / "TICKER_EUROSTOXX.csv"
    if p.exists():
        universe["eurostoxx50"] = _clean(_read_eurostoxx(p))

    # --- DAX -----------------------------------------------------------
    p = _DATA / "dax_companies.csv"
    if p.exists():
        universe["dax"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- CAC 40 --------------------------------------------------------
    p = _DATA / "cac40_companies.csv"
    if p.exists():
        universe["cac40"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- FTSE 100 -------------------------------------------------------
    p = _DATA / "ftse100_companies.csv"
    if p.exists():
        universe["ftse100"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- IBEX 35 --------------------------------------------------------
    p = _DATA / "ibex35_companies.csv"
    if p.exists():
        universe["ibex35"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- Nikkei 225 ----------------------------------------------------
    p = _DATA / "nikkei225_companies.csv"
    if p.exists():
        universe["nikkei225"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- FTSE MIB -------------------------------------------------------
    p = _DATA / "ftsemib_companies.csv"
    if p.exists():
        universe["ftsemib"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- CSI 300 --------------------------------------------------------
    p = _DATA / "csi300_companies.csv"
    if p.exists():
        universe["csi300"] = _clean(_read_col(p, "yfinance_ticker"))

    # --- Sector metadata -----------------------------------------------
    p = _DATA / "sector_metadata.csv"
    if p.exists():
        universe["sector_meta"] = _clean(_read_col(p, "Ticker"))

    # --- ETF holdings --------------------------------------------------
    holdings_dir = _DATA / "sector_holdings_clean"
    if holdings_dir.is_dir():
        universe["etf_holdings"] = _clean(_read_sector_holdings(holdings_dir))

    # Filtrar categorías vacías
    return {k: v for k, v in universe.items() if v}


def all_tickers(categories: Optional[List[str]] = None) -> List[str]:
    """
    Devuelve lista global de tickers únicos ordenados.
    Si *categories* se especifica, solo incluye esas categorías.
    """
    universe = build_universe()
    if categories:
        universe = {k: v for k, v in universe.items() if k in categories}
    seen, out = set(), []
    for lst in universe.values():
        for t in lst:
            if t not in seen:
                seen.add(t)
                out.append(t)
    return sorted(out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    u = build_universe()
    total = len(all_tickers())
    print(f"\n{'Categoría':<20} {'Tickers':>7}")
    print("-" * 30)
    for cat, tickers in sorted(u.items()):
        print(f"  {cat:<18} {len(tickers):>7}")
    print("-" * 30)
    print(f"  {'TOTAL (únicos)':<18} {total:>7}")
