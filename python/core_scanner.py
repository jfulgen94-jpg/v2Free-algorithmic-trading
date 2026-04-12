"""
================================================================================
CORE SCANNER v2Free — Motor de escaneo (PBS-BKS + Momentum + Volatilidad)
================================================================================
Version gratuita limitada:
  - 3 estrategias: PBS-BKS Normal, Momentum Puro, Volatilidad NASDAQ
  - Maximo 3 senales por estrategia (1 para Volatilidad beta)
  - Maximo 7 senales diarias totales
  - Salida: nombre completo, ticker, puntuacion, pullback actual, sector

Modulo independiente de la GUI.
================================================================================
"""

import csv
import pandas as pd
import numpy as np
import yfinance as yf
import os
import sys
import logging
from datetime import datetime
from itertools import combinations

try:
    from statsmodels.tsa.stattools import coint, adfuller
    _STATS_MODELS_AVAILABLE = True
except Exception:
    coint = None
    adfuller = None
    _STATS_MODELS_AVAILABLE = False

# Directorio base: funciona en dev y empaquetado con PyInstaller
if getattr(sys, 'frozen', False):
    _BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    _SCRIPT_DIR = os.path.dirname(sys.executable)
else:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    _BUNDLE_DIR = _SCRIPT_DIR

log = logging.getLogger("v2free_scanner")

# Diagnóstico de rutas al arrancar
log.info(f"[PATHS] frozen={getattr(sys, 'frozen', False)}, BUNDLE={_BUNDLE_DIR}, SCRIPT={_SCRIPT_DIR}")
for _csv_check in ['TICKERS_SP500.csv', 'TICKERS_NASDAQ100.csv', 'TICKER_EUROSTOXX.csv', 'sector_metadata.csv']:
    for _d in [_BUNDLE_DIR, _SCRIPT_DIR, os.path.join(_SCRIPT_DIR, '_internal')]:
        _fp = os.path.join(_d, _csv_check)
        if os.path.isfile(_fp):
            log.info(f"[PATHS] ✓ {_csv_check} en {_d}")
            break
    else:
        log.warning(f"[PATHS] ✗ {_csv_check} NO encontrado en ninguna ruta esperada")

# ============================================================================
# LIMITES FREE
# ============================================================================
MAX_SIGNALS_PER_STRATEGY = 3
MAX_SIGNALS_VOLATILITY = 1          # Beta: solo 1 señal para Volatilidad
MAX_SIGNALS_DAILY_TOTAL = 7
MAX_SIGNALS_PAIRS = 3
_LAST_PAIRS_SCAN_META = {}

# ============================================================================
# SECTOR ETF STRENGTH - Usa ETFs como sensores sectoriales
# ============================================================================
SECTOR_ETF_MAP = {
    'Technology': 'XLK',
    'Energy': 'XLE',
    'Real Estate': 'XLRE',
    'Healthcare': 'XLV',
    'Utilities': 'XLU',
    'Consumer Staples': 'XLP',
    'Financials': 'XLF',
    'Industrials': 'XLI',
    'Materials': 'XLB',
    'Communication': 'XLC',
    'SP500': 'SPY',
}


def _calculate_rsi(series, period=14):
    """Calcula RSI con EMAs para evitar NaN en la ventana inicial."""
    delta = series.diff().dropna()
    if delta.empty:
        return None
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)

    roll_up = up.ewm(alpha=1/period, min_periods=period).mean()
    roll_down = down.ewm(alpha=1/period, min_periods=period).mean()

    rs = roll_up / roll_down
    rsi_series = 100 - (100 / (1 + rs))
    return rsi_series.iloc[-1] if not rsi_series.empty else None


def calculate_sector_etf_strength(period='3mo', lookback_days=20):
    """Devuelve fuerza relativa de cada sector ETF (momentum + bias + RSI)."""
    try:
        from price_store import load_ticker as _ps_load
        _use_cache = True
    except ImportError:
        _use_cache = False

    scores = {}
    for sector, etf in SECTOR_ETF_MAP.items():
        try:
            if _use_cache:
                _df = _ps_load(etf)
                df = _df if (_df is not None and not _df.empty) else yf.download(etf, period=period, progress=False, auto_adjust=True)
            else:
                df = yf.download(etf, period=period, progress=False, auto_adjust=True)
            if df is None or df.empty:
                scores[sector] = None
                continue
            close = df['Close'].dropna() if 'Close' in df.columns else df.iloc[:, 0].dropna()
            if len(close) < 2:
                scores[sector] = None
                continue
            price_now = float(close.iloc[-1])
            lookback_index = min(lookback_days, len(close) - 1)
            price_prev = float(close.iloc[-1 - lookback_index])
            momentum = (price_now - price_prev) / price_prev if price_prev else 0

            sma20 = float(close.tail(lookback_days).mean()) if len(close) >= lookback_days else float(close.mean())
            bias = (price_now - sma20) / sma20 if sma20 else 0

            rsi = _calculate_rsi(close, period=14)

            scores[sector] = {
                'etf': etf,
                'price': price_now,
                'momentum': round(momentum, 4),
                'sma20_bias': round(bias, 4),
                'rsi': round(rsi, 2) if rsi is not None else None,
            }
        except Exception as e:
            log.debug(f"ETF strength error {etf}: {e}")
            scores[sector] = None
    return scores


def _metadata_matches(ticker: str, metadata_map: dict, allowed_sectors=None, allowed_subsectors=None, allowed_sizes=None, allowed_themes=None):
    if not metadata_map or ticker not in metadata_map:
        return True
    meta = metadata_map.get(ticker, {})
    if allowed_sectors and meta.get('sector', '') not in allowed_sectors:
        return False
    if allowed_subsectors and meta.get('subsector', '') not in allowed_subsectors:
        return False
    if allowed_sizes and meta.get('size', '') not in allowed_sizes:
        return False
    if allowed_themes and meta.get('theme', '') not in allowed_themes:
        return False
    return True


# ============================================================================
# UTILIDADES
# ============================================================================

def _to_scalar(value):
    if isinstance(value, pd.Series):
        return value.iloc[-1] if len(value) else np.nan
    if isinstance(value, (np.ndarray, list, tuple)):
        return value[-1] if len(value) else np.nan
    return value


def _sf(value):
    """Safe float."""
    val = _to_scalar(value)
    try:
        f = float(val)
        return None if np.isnan(f) else f
    except (TypeError, ValueError):
        return None


# ============================================================================
# LOADERS DE TICKERS
# ============================================================================

def _base_dir():
    """Directorio raiz del proyecto."""
    return os.path.abspath(os.path.join(_SCRIPT_DIR, '..', '..'))


def _find_csv(filename):
    """Busca un CSV en _BUNDLE_DIR, _SCRIPT_DIR, _internal, signals_desktop, y raiz del proyecto."""
    candidates = [
        os.path.join(_BUNDLE_DIR, filename),
        os.path.join(_SCRIPT_DIR, filename),
        os.path.join(_SCRIPT_DIR, '_internal', filename),
        os.path.join(_SCRIPT_DIR, '..', 'signals_desktop', filename),
        os.path.join(_base_dir(), filename),
    ]
    for p in candidates:
        ap = os.path.abspath(p)
        if os.path.isfile(ap):
            log.debug(f"CSV encontrado: {filename} -> {ap}")
            return ap
    log.error(f"CSV NO encontrado: {filename}. Buscado en: {[os.path.abspath(c) for c in candidates]}")
    return None


def load_sp500():
    """Devuelve (tickers, sector_map) del SP500."""
    p = _find_csv('TICKERS_SP500.csv')
    if p:
        df = pd.read_csv(p)
        tickers = df['Symbol'].tolist()
        sector_map = dict(zip(df['Symbol'], df['GICS Sector']))
        return tickers, sector_map
    log.warning("TICKERS_SP500.csv no encontrado")
    return [], {}


def load_sector_metadata() -> tuple[list[str], dict]:
    """Devuelve (tickers, metadata_map) desde sector_metadata.csv."""
    p = _find_csv('sector_metadata.csv')
    if p:
        df = pd.read_csv(p, dtype=str).fillna('')
        tickers = df['Ticker'].tolist()
        metadata_map = {}
        for _, row in df.iterrows():
            ticker = row['Ticker']
            metadata_map[ticker] = {
                'ticker': ticker,
                'company': row.get('Company', ''),
                'sector': row.get('Sector', ''),
                'subsector': row.get('Subsector', ''),
                'theme': row.get('Theme', ''),
                'size': row.get('Size', ''),
                'region': row.get('Region', ''),
                'marketCapBucket': row.get('MarketCapBucket', ''),
                'exchange': row.get('Exchange', ''),
                'sectorETF': row.get('SectorETF', ''),
                'source': row.get('Source', ''),
            }
        return tickers, metadata_map
    return [], {}


def load_sector_metadata_names() -> dict:
    p = _find_csv('sector_metadata.csv')
    if p:
        df = pd.read_csv(p, dtype=str).fillna('')
        return dict(zip(df['Ticker'], df['Company']))
    return {}


def load_sp500_names() -> dict:
    """Devuelve {ticker: company_name} del SP500."""
    _, metadata_map = load_sector_metadata()
    if metadata_map:
        return {
            ticker: data.get('company', '')
            for ticker, data in metadata_map.items()
            if data.get('source', '').upper() == 'SP500'
        }
    p = _find_csv('TICKERS_SP500.csv')
    if p:
        df = pd.read_csv(p)
        return dict(zip(df['Symbol'], df['Security']))
    return {}


def load_nasdaq():
    _, metadata_map = load_sector_metadata()
    if metadata_map:
        tickers = [ticker for ticker, data in metadata_map.items() if data.get('source', '').upper() == 'NASDAQ100']
        sector_map = {ticker: data.get('sector', '') for ticker, data in metadata_map.items() if data.get('source', '').upper() == 'NASDAQ100'}
        return tickers, sector_map
    p = _find_csv('TICKERS_NASDAQ100.csv')
    if p:
        df = pd.read_csv(p)
        tickers = df['Ticker'].tolist()
        sector_map = dict(zip(df['Ticker'], df['Sector']))
        return tickers, sector_map
    log.warning("TICKERS_NASDAQ100.csv no encontrado")
    return [], {}


def load_nasdaq_names() -> dict:
    """Devuelve {ticker: company_name} del NASDAQ100."""
    _, metadata_map = load_sector_metadata()
    if metadata_map:
        return {
            ticker: data.get('company', '')
            for ticker, data in metadata_map.items()
            if data.get('source', '').upper() == 'NASDAQ100'
        }
    p = _find_csv('TICKERS_NASDAQ100.csv')
    if p:
        df = pd.read_csv(p)
        return dict(zip(df['Ticker'], df['Company']))
    return {}


def load_eurostoxx():
    _, metadata_map = load_sector_metadata()
    if metadata_map:
        tickers = [ticker for ticker, data in metadata_map.items() if data.get('source', '').upper() == 'EUROSTOXX']
        sector_map = {ticker: data.get('sector', '') for ticker, data in metadata_map.items() if data.get('source', '').upper() == 'EUROSTOXX'}
        return tickers, sector_map
    p = _find_csv('TICKER_EUROSTOXX.csv')
    if p:
        try:
            with open(p, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            header_idx = 0
            for i, line in enumerate(lines):
                if line.strip().startswith('Ticker,'):
                    header_idx = i
                    break
            from io import StringIO
            csv_text = ''.join(lines[header_idx:])
            df = pd.read_csv(StringIO(csv_text))
            tickers = df['Ticker'].dropna().tolist()
            sector_map = dict(zip(df['Ticker'], df['Sector']))
            return tickers, sector_map
        except Exception as e:
            log.warning(f"Error leyendo EUROSTOXX CSV: {e}")
    fallback = [
        'ADS.DE', 'AIR.PA', 'ALV.DE', 'ABI.BR', 'BAS.DE', 'BAYN.DE',
        'BMW.DE', 'BNP.PA', 'BN.PA', 'DB1.DE', 'DTE.DE', 'ENEL.MI',
        'ENI.MI', 'EL.PA', 'IBE.MC', 'IFX.DE', 'INGA.AS', 'ISP.MI',
        'MC.PA', 'MBG.DE', 'OR.PA', 'PRX.AS', 'RMS.PA', 'SAF.PA',
        'SAN.PA', 'SAN.MC', 'SAP.DE', 'SIE.DE', 'SU.PA', 'TTE.PA',
        'MUV2.DE', 'AI.PA', 'ASML.AS', 'CS.PA', 'BBVA.MC', 'AD.AS',
    ]
    return fallback, {t: 'EUROSTOXX' for t in fallback}


def load_eurostoxx_names() -> dict:
    _, metadata_map = load_sector_metadata()
    if metadata_map:
        return {
            ticker: data.get('company', '')
            for ticker, data in metadata_map.items()
            if data.get('source', '').upper() == 'EUROSTOXX'
        }
    p = _find_csv('TICKER_EUROSTOXX.csv')
    if p:
        try:
            with open(p, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            header_idx = 0
            for i, line in enumerate(lines):
                if line.strip().startswith('Ticker,'):
                    header_idx = i
                    break
            from io import StringIO
            csv_text = ''.join(lines[header_idx:])
            df = pd.read_csv(StringIO(csv_text))
            return dict(zip(df['Ticker'].dropna(), df['Name'].dropna()))
        except Exception:
            pass
    return {}


def load_dax():
    """Carga tickers del DAX 40."""
    p = _find_csv('dax_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            tickers = df['yfinance_ticker'].dropna().str.strip().tolist()
            sector_map = {t: 'DAX' for t in tickers}
            return tickers, sector_map
        except Exception as e:
            log.warning(f"Error leyendo dax_companies.csv: {e}")
    return [], {}


def load_dax_names() -> dict:
    p = _find_csv('dax_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            return dict(zip(df['yfinance_ticker'].dropna().str.strip(),
                            df['company'].dropna()))
        except Exception:
            pass
    return {}


def load_ftse100():
    """Carga tickers del FTSE 100."""
    p = _find_csv('ftse100_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            tickers = df['yfinance_ticker'].dropna().str.strip().tolist()
            sector_col = df.get('sector', pd.Series(dtype=str))
            sector_map = {t: (str(sector_col.iloc[i]) if i < len(sector_col) else 'FTSE100')
                          for i, t in enumerate(tickers)}
            return tickers, sector_map
        except Exception as e:
            log.warning(f"Error leyendo ftse100_companies.csv: {e}")
    return [], {}


def load_ftse100_names() -> dict:
    p = _find_csv('ftse100_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            return dict(zip(df['yfinance_ticker'].dropna().str.strip(),
                            df['company'].dropna()))
        except Exception:
            pass
    return {}


def load_ibex35():
    """Carga tickers del IBEX 35."""
    p = _find_csv('ibex35_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            tickers = df['yfinance_ticker'].dropna().str.strip().tolist()
            sector_col = df.get('sector', pd.Series(dtype=str))
            sector_map = {t: (str(sector_col.iloc[i]) if i < len(sector_col) else 'IBEX35')
                          for i, t in enumerate(tickers)}
            return tickers, sector_map
        except Exception as e:
            log.warning(f"Error leyendo ibex35_companies.csv: {e}")
    return [], {}


def load_ibex35_names() -> dict:
    p = _find_csv('ibex35_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            return dict(zip(df['yfinance_ticker'].dropna().str.strip(),
                            df['company'].dropna()))
        except Exception:
            pass
    return {}


def load_cac40():
    """Carga tickers del CAC 40."""
    p = _find_csv('cac40_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            tickers = df['yfinance_ticker'].dropna().str.strip().tolist()
            sector_col = df.get('sector', pd.Series(dtype=str))
            sector_map = {t: (str(sector_col.iloc[i]) if i < len(sector_col) else 'CAC40')
                          for i, t in enumerate(tickers)}
            return tickers, sector_map
        except Exception as e:
            log.warning(f"Error leyendo cac40_companies.csv: {e}")
    return [], {}


def load_cac40_names() -> dict:
    p = _find_csv('cac40_companies.csv')
    if p:
        try:
            df = pd.read_csv(p, encoding='utf-8-sig', on_bad_lines='skip', dtype=str)
            return dict(zip(df['yfinance_ticker'].dropna().str.strip(),
                            df['company'].dropna()))
        except Exception:
            pass
    return {}


def load_all_names() -> dict:
    """Carga todos los nombres de empresa de los indices."""
    names: dict = {}
    names.update(load_sp500_names())
    names.update(load_nasdaq_names())
    names.update(load_eurostoxx_names())
    names.update(load_dax_names())
    names.update(load_ftse100_names())
    names.update(load_ibex35_names())
    names.update(load_cac40_names())
    known = {
        'SMCI': 'Super Micro Computer', 'CVNA': 'Carvana', 'APP': 'AppLovin',
        'HOOD': 'Robinhood', 'PLTR': 'Palantir', 'COIN': 'Coinbase',
        'CEG': 'Constellation Energy', 'AVGO': 'Broadcom', 'NVDA': 'NVIDIA',
        'NFLX': 'Netflix', 'TSLA': 'Tesla', 'NET': 'Cloudflare',
        'BKR': 'Baker Hughes', 'DDOG': 'Datadog', 'QUBT': 'Quantum Computing',
        'IONQ': 'IonQ', 'RGTI': 'Rigetti Computing', 'UPST': 'Upstart',
        'PLUG': 'Plug Power', 'MSTR': 'MicroStrategy', 'AFRM': 'Affirm',
        'FUTU': 'Futu Holdings', 'BILI': 'Bilibili', 'U': 'Unity Software',
        'SOFI': 'SoFi Technologies', 'RBLX': 'Roblox', 'FSLR': 'First Solar',
    }
    for k, v in known.items():
        if k not in names:
            names[k] = v
    return names


def load_tickers(index_name: str):
    loaders = {
        'SP500':     load_sp500,
        'NASDAQ':    load_nasdaq,
        'EUROSTOXX': load_eurostoxx,
        'DAX':       load_dax,
        'FTSE100':   load_ftse100,
        'IBEX35':    load_ibex35,
        'CAC40':     load_cac40,
    }
    loader = loaders.get(index_name)
    if loader:
        return loader()
    return [], {}


# ============================================================================
# DESCARGA DE DATOS
# ============================================================================

_BATCH_SIZE = 50  # tickers per yfinance batch call


def _ps_to_scanner_format(df: pd.DataFrame):
    """Convierte DataFrame de price_store (DatetimeIndex, OHLCV uppercase)
    al formato de scanner: columnas lowercase + columna 'date'."""
    if df is None or df.empty:
        return None
    df = df.copy().reset_index()
    col_map = {
        'Date': 'date', 'Open': 'open', 'High': 'high',
        'Low':  'low',  'Close': 'close', 'Volume': 'volume',
    }
    df = df.rename(columns=col_map)
    required = ['date', 'open', 'high', 'low', 'close']
    if not all(c in df.columns for c in required):
        return None
    if 'volume' not in df.columns:
        df['volume'] = 0.0
    df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(0).astype(float)
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    for col in ('open', 'high', 'low', 'close'):
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna(subset=['close'])
    if len(df) < 5:
        return None
    return df[['date', 'open', 'high', 'low', 'close', 'volume']].copy()


def _normalize_df(df):
    """Normalize a single-ticker DataFrame to standard columns.
    Returns cleaned DataFrame or None if insufficient data."""
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]
    df = df.reset_index()
    col_map = {}
    for c in df.columns:
        cl = str(c).lower().strip()
        if cl in ('date', 'datetime', 'index'):
            col_map[c] = 'date'
        elif cl == 'open':
            col_map[c] = 'open'
        elif cl == 'high':
            col_map[c] = 'high'
        elif cl == 'low':
            col_map[c] = 'low'
        elif cl in ('close', 'adj close', 'adj_close'):
            if 'close' not in col_map.values():
                col_map[c] = 'close'
        elif cl == 'volume':
            col_map[c] = 'volume'
    df = df.rename(columns=col_map)
    required = ['close', 'high', 'low', 'open']
    if not all(c in df.columns for c in required):
        return None
    if 'volume' not in df.columns:
        df['volume'] = 0.0
    if 'date' not in df.columns:
        df['date'] = df.index
    df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(0).astype(float)
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    for col in ('open', 'high', 'low', 'close'):
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna(subset=['close'])
    if df.empty or len(df) < 5:
        return None
    return df[['date', 'open', 'high', 'low', 'close', 'volume']].copy()


def download_data(universe: list, years=5, progress_cb=None):
    """
    Carga históricos OHLCV desde price_store (caché local parquet).
    Si un ticker no está en caché o está desactualizado, lo descarga de yfinance.
    Devuelve dict { ticker: DataFrame } con columnas [date, open, high, low, close, volume].
    """
    # Intentar usar price_store; fallback al método original si no está disponible
    try:
        from price_store import bulk_download as _ps_bulk
        _use_cache = True
    except ImportError:
        _use_cache = False

    if not _use_cache:
        # ── Fallback: descarga directa (comportamiento original) ──────────────
        end   = pd.Timestamp.now('UTC').normalize()
        start = end - pd.Timedelta(days=365 * years + 30)
        data  = {}
        total = max(len(universe), 1)
        for batch_start in range(0, len(universe), _BATCH_SIZE):
            batch     = universe[batch_start:batch_start + _BATCH_SIZE]
            batch_num = batch_start // _BATCH_SIZE + 1
            if progress_cb:
                progress_cb(int(batch_start / total * 50),
                            f"Descargando batch {batch_num} ({len(batch)} tickers)...")
            try:
                if len(batch) == 1:
                    raw = yf.download(batch[0], start=start, end=end, interval="1d", progress=False)
                    ndf = _normalize_df(raw)
                    if ndf is not None:
                        data[batch[0]] = ndf
                else:
                    raw = yf.download(batch, start=start, end=end, interval="1d",
                                      progress=False, group_by='ticker', threads=True)
                    if raw is None or raw.empty:
                        continue
                    for ticker in batch:
                        try:
                            tdf = raw[ticker].copy().dropna(how='all') \
                                  if isinstance(raw.columns, pd.MultiIndex) \
                                  and ticker in raw.columns.get_level_values(0).unique() \
                                  else raw.copy()
                            ndf = _normalize_df(tdf)
                            if ndf is not None:
                                data[ticker] = ndf
                        except Exception as e:
                            log.debug(f"Error procesando {ticker} del batch: {e}")
            except Exception as e:
                log.warning(f"Batch {batch_num} failed ({e}), fallback individual")
                for ticker in batch:
                    try:
                        ndf = _normalize_df(yf.download(ticker, start=start, end=end,
                                                        interval="1d", progress=False))
                        if ndf is not None:
                            data[ticker] = ndf
                    except Exception:
                        pass
        if progress_cb:
            progress_cb(50, f"Descargados {len(data)} de {total} tickers")
        return data

    # ── Ruta principal: price_store caché ─────────────────────────────────────
    total     = max(len(universe), 1)
    done_ref  = [0]

    def _on_progress(done, _total, ticker):
        done_ref[0] = done
        if progress_cb:
            progress_cb(int(done / total * 50), f"Cargando {ticker}...")

    # Usar period='2y' (máximo en caché); es suficiente para todas las estrategias
    raw = _ps_bulk(universe, period='2y', skip_fresh=True, on_progress=_on_progress)

    data = {}
    for ticker, df in raw.items():
        ndf = _ps_to_scanner_format(df)
        if ndf is not None:
            data[ticker] = ndf

    if progress_cb:
        progress_cb(50, f"Cargados {len(data)} de {total} tickers desde caché")
    log.info(f"[download_data] {len(data)}/{len(universe)} tickers listos (price_store)")
    return data


# ============================================================================
# INDICADORES
# ============================================================================

def calc_pbs_indicators(df):
    """RSI14, MACD, SMAs, EMA200, RVOL, ATR14, StochK, Drawdown 60d."""
    df = df.copy()
    c = pd.to_numeric(df['close'], errors='coerce').ffill().bfill()
    h = pd.to_numeric(df['high'], errors='coerce').ffill().bfill()
    lo = pd.to_numeric(df['low'], errors='coerce').ffill().bfill()
    v = pd.to_numeric(df['volume'], errors='coerce').fillna(0)

    delta = c.diff()
    gain = delta.where(delta > 0, 0.0).rolling(14, min_periods=1).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(14, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    df['rsi_14'] = (100 - (100 / (1 + rs))).fillna(50)

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df['macd_line'] = ema12 - ema26
    df['macd_signal'] = df['macd_line'].ewm(span=9, adjust=False).mean()

    df['sma20'] = c.rolling(20).mean()
    df['sma50'] = c.rolling(50).mean()
    df['sma200'] = c.rolling(200).mean()
    df['ema200'] = c.ewm(span=200, adjust=False).mean()

    df['avg_volume_20d'] = v.rolling(20, min_periods=1).mean()
    vol_denom = df['avg_volume_20d'].replace(0, np.nan)
    df['rvol20'] = (v / vol_denom).fillna(0)
    df['volume_score'] = (v / (2.0 * vol_denom)).clip(0, 1).fillna(0)

    prev_c = c.shift(1)
    tr = pd.concat([
        (h - lo).abs(), (h - prev_c).abs(), (lo - prev_c).abs()
    ], axis=1).max(axis=1)
    df['atr14'] = tr.rolling(14, min_periods=1).mean()
    df['atr14_ratio'] = (df['atr14'] / c.replace(0, np.nan)).fillna(0)
    df['atr14_pct'] = df['atr14_ratio'] * 100

    low14 = lo.rolling(14, min_periods=1).min()
    high14 = h.rolling(14, min_periods=1).max()
    denom_stoch = (high14 - low14).replace(0, np.nan)
    df['stoch_k'] = (((c - low14) / denom_stoch) * 100).fillna(50)

    df['rolling_max_60'] = h.rolling(window=60, min_periods=1).max()
    rm60 = df['rolling_max_60'].replace(0, np.nan)
    df['drawdown_pct'] = ((c - rm60) / rm60 * 100).fillna(0)
    return df


def calc_momentum_indicators(df):
    """ROC multi-periodo, RSI, ADX, SMAs."""
    df = df.copy()
    c = pd.to_numeric(df['close'], errors='coerce').ffill().bfill()
    h = pd.to_numeric(df['high'], errors='coerce').ffill().bfill()
    lo = pd.to_numeric(df['low'], errors='coerce').ffill().bfill()
    v = pd.to_numeric(df['volume'], errors='coerce').fillna(0)

    df['roc_252'] = c.pct_change(252) * 100
    df['roc_126'] = c.pct_change(126) * 100
    df['roc_63'] = c.pct_change(63) * 100
    df['roc_21'] = c.pct_change(21) * 100
    df['sma200'] = c.rolling(200).mean()
    df['sma50'] = c.rolling(50).mean()

    delta = c.diff()
    gain = delta.where(delta > 0, 0).rolling(14, min_periods=1).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    df['rsi'] = (100 - (100 / (1 + rs))).fillna(50)

    df['high_low'] = h - lo
    df['high_close'] = (h - c.shift()).abs()
    df['low_close'] = (lo - c.shift()).abs()
    df['tr'] = df[['high_low', 'high_close', 'low_close']].max(axis=1)
    df['atr'] = df['tr'].rolling(14, min_periods=1).mean()
    up_move = h - h.shift()
    down_move = lo.shift() - lo
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0)
    atr_safe = df['atr'].replace(0, np.nan)
    df['plus_di'] = (100 * (pd.Series(plus_dm, index=df.index).rolling(14, min_periods=1).mean() / atr_safe)).fillna(0)
    df['minus_di'] = (100 * (pd.Series(minus_dm, index=df.index).rolling(14, min_periods=1).mean() / atr_safe)).fillna(0)
    di_sum = (df['plus_di'] + df['minus_di']).replace(0, np.nan)
    df['dx'] = (100 * abs(df['plus_di'] - df['minus_di']) / di_sum).fillna(0)
    df['adx'] = df['dx'].rolling(14, min_periods=1).mean().fillna(0)
    df['vol_avg_20'] = v.rolling(20, min_periods=1).mean()

    # Drawdown para pullback actual
    df['rolling_max_60'] = h.rolling(window=60, min_periods=1).max()
    rm60 = df['rolling_max_60'].replace(0, np.nan)
    df['drawdown_pct'] = ((c - rm60) / rm60 * 100).fillna(0)
    return df


# ============================================================================
# CONFIDENCE SCORE (PBS)
# ============================================================================

def confidence_score_ext(opp):
    hist = opp.get('pullback_history', {})
    try: T = float(hist.get('breakout_ratio', 0.0) or 0.0)
    except: T = 0.0
    try: avg_reb = float(hist.get('avg_rebound', 0.0) or 0.0)
    except: avg_reb = 0.0
    G = min(avg_reb / 0.5, 1.0)
    try: V = float(opp.get('volume_score', 0.0) or 0.0)
    except: V = 0.0
    V = min(max(V, 0.0), 1.0)

    pa = opp.get('pullback_actual', {})
    depth = pa.get('depth', 0.0) if isinstance(pa, dict) else 0.0
    if depth is None: depth = 0.0
    atr_ratio = max(0.5, min(opp.get('atr14_ratio', 1.0) or 1.0, 2.5))
    pmin = -0.08 * atr_ratio
    pmax = -0.20 * atr_ratio
    if depth >= pmin: P = 0.0
    elif depth <= pmax: P = 1.0
    else: P = (abs(depth) - abs(pmin)) / (abs(pmax) - abs(pmin))

    sector = (opp.get('sector', '') or '').upper()
    if any(k in sector for k in ("SEMICONDUCTOR", "TECHNOLOGY", "INFORMATION TECH", "SOFTWARE")):
        S = 0.80
    elif any(k in sector for k in ("CONSUMER DISC", "RETAIL")): S = 0.60
    elif any(k in sector for k in ("FINANC", "BANK")): S = 0.50
    elif any(k in sector for k in ("HEALTH", "BIOTECH", "PHARMA")): S = 0.40
    elif any(k in sector for k in ("ENERGY", "OIL", "GAS")): S = 0.35
    else: S = 0.30

    score = 0.15 * V + 0.30 * T + 0.20 * G + 0.20 * P + 0.15 * S
    return round(min(max(score, 0.0), 1.0), 3)


# ============================================================================
# PATRONES PBS
# ============================================================================

def _check_p1(r: dict) -> bool:
    rsi = _sf(r.get('rsi_14')); rvol = _sf(r.get('rvol20'))
    atr_pct = _sf(r.get('atr14_pct')); vol = _sf(r.get('volume_score'))
    if rsi is None or rvol is None or atr_pct is None or vol is None: return False
    return vol >= 0.5 and 0 <= rsi <= 50 and rvol >= 0.5 and atr_pct >= 2.5

def _check_p2(r: dict) -> bool:
    rsi = _sf(r.get('rsi_14')); rvol = _sf(r.get('rvol20'))
    atr_pct = _sf(r.get('atr14_pct')); vol = _sf(r.get('volume_score'))
    if rsi is None or rvol is None or atr_pct is None or vol is None: return False
    return vol >= 0.5 and 30 <= rsi <= 70 and rvol >= 0.5 and atr_pct >= 3.5

def _check_p3(r: dict) -> bool:
    rsi = _sf(r.get('rsi_14')); rvol = _sf(r.get('rvol20'))
    atr_pct = _sf(r.get('atr14_pct')); vol = _sf(r.get('volume_score'))
    if rsi is None or rvol is None or atr_pct is None or vol is None: return False
    return vol >= 1.0 and 30 <= rsi <= 70 and rvol >= 0.7 and atr_pct >= 2.5

def _check_p4(r: dict) -> bool:
    rsi = _sf(r.get('rsi_14')); macd = _sf(r.get('macd_line'))
    atr_r = _sf(r.get('atr14_ratio')); sk = _sf(r.get('stoch_k'))
    if rsi is None or macd is None or atr_r is None or sk is None: return False
    return rsi < 20 and macd > 0.1 and atr_r > 0.02 and sk < 40

def _check_p5(r: dict) -> bool:
    rsi = _sf(r.get('rsi_14')); macd = _sf(r.get('macd_line'))
    atr_r = _sf(r.get('atr14_ratio')); sk = _sf(r.get('stoch_k'))
    if rsi is None or macd is None or atr_r is None or sk is None: return False
    return rsi < 40 and macd > 0.0 and atr_r > 0.02 and sk < 20

PATTERN_CHECKS = [
    ("P1", _check_p1), ("P2", _check_p2), ("P3", _check_p3),
    ("P4", _check_p4), ("P5", _check_p5),
]


def _pbs_historical_metrics(df, idx, lookback=252):
    DEFAULT = {'breakout_ratio': 0.40, 'avg_rebound': 0.15, 'total_pullbacks': 0}
    if idx < lookback or 'drawdown_pct' not in df.columns:
        return DEFAULT
    pullbacks = []
    i = max(60, idx - lookback)
    while i < idx - 20:
        dd = _sf(df.iloc[i].get('drawdown_pct'))
        if dd is not None and -25 <= dd <= -8:
            cv = _sf(df.iloc[i].get('close'))
            if cv and cv > 0:
                future = df.iloc[i:min(i + 20, len(df))]
                reb = (future['high'].max() - cv) / cv
                pullbacks.append(reb)
                i += 10; continue
        i += 1
    if not pullbacks: return DEFAULT
    breakouts = [r for r in pullbacks if r >= 0.10]
    return {
        'breakout_ratio': round(len(breakouts) / len(pullbacks), 3),
        'avg_rebound': round(np.mean(breakouts), 3) if breakouts else 0.15,
        'total_pullbacks': len(pullbacks)
    }


# ============================================================================
# FUNDAMENTALES — Yahoo Finance con caché en memoria (TTL 24h)
# ============================================================================

_fundamentals_cache: dict = {}
_FUND_CACHE_TTL_SECONDS = 86400  # 24 horas


def _fetch_fundamentals(ticker: str) -> dict:
    """
    Obtiene métricas fundamentales de Yahoo Finance con caché por sesión.
    Datos: revenueGrowth, earningsGrowth, grossMargins, operatingMargins, returnOnEquity, forwardPE.
    Devuelve dict vacío si falla (el score se tratará como neutro).
    """
    now = datetime.now()
    cached = _fundamentals_cache.get(ticker)
    if cached and (now - cached.get('_ts', now)).total_seconds() < _FUND_CACHE_TTL_SECONDS:
        return cached
    try:
        info = yf.Ticker(ticker).info
        data = {
            '_ts': now,
            'revenue_growth':     info.get('revenueGrowth'),      # p.ej. 0.22 = +22%
            'earnings_growth':    info.get('earningsGrowth'),      # p.ej. 0.35 = +35%
            'gross_margins':      info.get('grossMargins'),        # p.ej. 0.67 = 67%
            'operating_margins':  info.get('operatingMargins'),    # p.ej. 0.25 = 25%
            'return_on_equity':   info.get('returnOnEquity'),      # p.ej. 0.30 = 30%
            'forward_pe':         info.get('forwardPE'),           # p.ej. 24.5
            'trailing_pe':        info.get('trailingPE'),
            'debt_to_equity':     info.get('debtToEquity'),
        }
        _fundamentals_cache[ticker] = data
        return data
    except Exception as e:
        log.debug(f"[FUND] {ticker}: {e}")
        return {}


def calc_fundamental_score(info: dict) -> float:
    """
    Puntúa fundamentales en escala 0-1.
    Componentes:
      F_rev   (35%) — crecimiento de ingresos:   -20%→0, 0%→0.3, +30%+→1.0
      F_earn  (35%) — crecimiento de beneficios: -20%→0, 0%→0.25, +40%+→1.0
      F_marg  (20%) — margen bruto:               <20%→0, 40%→0.57, 70%+→1.0
      F_roe   (10%) — return on equity:           <0→0, 15%→0.5, 30%+→1.0
    Devuelve 0.50 (neutro) cuando no hay datos.
    """
    if not info:
        return 0.50

    rg = info.get('revenue_growth')
    f_rev = max(0.0, min(1.0, (rg + 0.20) / 0.50)) if rg is not None else 0.50

    eg = info.get('earnings_growth')
    f_earn = max(0.0, min(1.0, (eg + 0.20) / 0.60)) if eg is not None else 0.50

    gm = info.get('gross_margins')
    f_marg = max(0.0, min(1.0, gm / 0.70)) if gm is not None else 0.50

    roe = info.get('return_on_equity')
    f_roe = max(0.0, min(1.0, roe / 0.30)) if roe is not None else 0.50

    return round(0.35 * f_rev + 0.35 * f_earn + 0.20 * f_marg + 0.10 * f_roe, 3)


# ============================================================================
# SCANS — devuelven lista de dicts (limitadas a MAX_SIGNALS_PER_STRATEGY)
# ============================================================================

def calc_ytd_return(df) -> float:
    """YTD % return: primer día hábil del año actual → último close."""
    try:
        c = pd.to_numeric(df['close'], errors='coerce').dropna()
        if c.empty:
            return 0.0
        year_start = pd.Timestamp(datetime.now().year, 1, 1)
        after_jan1 = c[c.index >= year_start]
        if after_jan1.empty:
            return 0.0
        price_jan1 = float(after_jan1.iloc[0])
        price_now  = float(c.iloc[-1])
        if price_jan1 <= 0:
            return 0.0
        return round((price_now - price_jan1) / price_jan1 * 100, 1)
    except Exception:
        return 0.0


def scan_pbs(indexes=None, progress_cb=None, allowed_sectors=None, allowed_subsectors=None, allowed_sizes=None, allowed_themes=None):
    """
    PBS-BKS Normal: pullback -8% a -25%, tendencia alcista, patrones, score >= 0.40.
    LIMITADO a 3 mejores senales (version Free).
    Devuelve [{'ticker','name','score','pullback_actual','sector'}, ...]

    allowed_sectors, allowed_subsectors, allowed_sizes, allowed_themes: iterable para filtro.
    """
    if indexes is None:
        indexes = ['SP500', 'NASDAQ']

    all_tickers = []
    sector_map = {}
    _, metadata_map = load_sector_metadata()

    for idx in indexes:
        t, s = load_tickers(idx)
        log.info(f"PBS: indice {idx} -> {len(t)} tickers cargados")
        all_tickers.extend(t)
        sector_map.update(s)

    if metadata_map:
        all_tickers = [t for t in all_tickers if _metadata_matches(t, metadata_map, allowed_sectors, allowed_subsectors, allowed_sizes, allowed_themes)]
        log.info(f"PBS: tras filtro metadata {len(all_tickers)} tickers")

    all_tickers = list(dict.fromkeys(all_tickers))
    log.info(f"PBS: total {len(all_tickers)} tickers unicos")

    if not all_tickers:
        log.error("PBS: 0 tickers cargados! Los CSVs no se encontraron.")
        return []

    name_map = load_all_names()
    data = download_data(all_tickers, years=5, progress_cb=progress_cb)
    log.info(f"PBS: {len(data)} tickers descargados de {len(all_tickers)}")
    total = max(len(data), 1)
    results = []

    for i, (ticker, df) in enumerate(data.items()):
        if progress_cb and i % 20 == 0:
            progress_cb(50 + int((i + 1) / total * 50), f"PBS: analizando {ticker}...")
        try:
            if df is None or df.empty or len(df) < 260:
                continue

            df = calc_pbs_indicators(df)
            idx = len(df) - 1
            row = df.iloc[idx]

            drawdown = _sf(row.get('drawdown_pct'))
            if drawdown is None or not (-25 <= drawdown <= -8):
                continue
            depth = drawdown / 100.0

            close_val = _sf(row.get('close'))
            sma50_val = _sf(row.get('sma50'))
            sma200_val = _sf(row.get('sma200'))
            if close_val is None or sma50_val is None or sma200_val is None:
                continue
            if not (close_val > sma200_val and sma50_val > sma200_val):
                continue

            hist = _pbs_historical_metrics(df, idx)
            vol_score = _sf(row.get('volume_score')) or 0.0
            atr14_ratio = _sf(row.get('atr14_ratio')) or 0.01
            volume = _sf(row.get('volume')) or 0.0
            avg_vol = _sf(row.get('avg_volume_20d')) or 1.0
            vol_ratio = volume / avg_vol if avg_vol > 0 else 0.0
            sector = sector_map.get(ticker, "Desconocido")

            opp = {
                'ticker': ticker, 'current_price': close_val,
                'pullback_actual': {'pullback': True, 'depth': depth},
                'sector': sector, 'pullback_history': hist,
                'volume_score': vol_score, 'atr14_ratio': atr14_ratio,
            }

            row_dict = row.to_dict()
            patterns = [name for name, fn in PATTERN_CHECKS if fn(row_dict)]
            if not patterns and drawdown <= -12 and vol_ratio >= 0.8:
                patterns.append("Base")
            if not patterns:
                continue

            score = confidence_score_ext(opp)
            if score < 0.40:
                continue

            # ---- Datos profesionales de analista ----
            rsi_val = _sf(row.get('rsi_14')) or 50.0
            macd_val = _sf(row.get('macd_line')) or 0.0
            macd_sig = _sf(row.get('macd_signal')) or 0.0
            rvol_val = _sf(row.get('rvol20')) or 0.0
            atr_pct_val = _sf(row.get('atr14_pct')) or 0.0
            stoch_val = _sf(row.get('stoch_k')) or 50.0
            sma200_val_r = round(float(sma200_val), 2)
            sma50_val_r = round(float(sma50_val), 2) if sma50_val else 0.0

            # Stop Loss: -10% desde precio actual (proteccion ante grandes caidas)
            stop_loss = round(float(close_val) * 0.90, 2)
            # Target: ratio R:R 2:1 → si riesgo es 10%, beneficio minimo 20%
            target = round(float(close_val) * 1.20, 2)
            # Riesgo en $ por accion
            riesgo_usd = round(float(close_val) - stop_loss, 2)
            beneficio_usd = round(target - float(close_val), 2)

            results.append({
                'ticker': ticker,
                'name': name_map.get(ticker, ticker),
                'score': score,
                'pullback_actual': round(drawdown, 1),
                'sector': sector,
                'patterns': ",".join(patterns),
                'price': round(float(close_val), 2),
                # Indicadores profesionales
                'rsi': round(rsi_val, 1),
                'macd': round(macd_val, 3),
                'macd_signal': round(macd_sig, 3),
                'rvol': round(rvol_val, 2),
                'atr_pct': round(atr_pct_val, 2),
                'stochastic': round(stoch_val, 1),
                'sma50': sma50_val_r,
                'sma200': sma200_val_r,
                # Plan de trading
                'stop_loss': stop_loss,
                'target': target,
                'riesgo_usd': riesgo_usd,
                'beneficio_usd': beneficio_usd,
                'ratio_rr': '1:2',
                'ytd_pct': calc_ytd_return(df),
            })
        except Exception as e:
            log.debug(f"PBS error en {ticker}: {e}")
            continue

    results.sort(key=lambda x: x['score'], reverse=True)
    # LIMITE FREE: maximo 3 senales
    results = results[:MAX_SIGNALS_PER_STRATEGY]
    log.info(f"PBS scan (Free): {len(results)} senales (limitado a {MAX_SIGNALS_PER_STRATEGY})")
    return results


def scan_momentum(index_name='SP500', progress_cb=None, allowed_sectors=None, allowed_subsectors=None, allowed_sizes=None, allowed_themes=None):
    """
    Momentum Puro: ROC > 0, RSI > 50, ADX > 20, price > SMA200.
    LIMITADO a 3 mejores senales (version Free).
    """
    tickers, sector_map = load_tickers(index_name)
    log.info(f"Momentum {index_name}: {len(tickers)} tickers cargados")
    if not tickers:
        log.error(f"Momentum {index_name}: 0 tickers! CSV no encontrado.")
        return []

    _, metadata_map = load_sector_metadata()
    if metadata_map:
        tickers = [t for t in tickers if _metadata_matches(t, metadata_map, allowed_sectors, allowed_subsectors, allowed_sizes, allowed_themes)]
        log.info(f"Momentum {index_name}: tras filtro metadata {len(tickers)} tickers")

    if not tickers:
        log.warning(f"Momentum {index_name}: 0 tickers tras filtro metadata")
        return []

    name_map = load_all_names()
    data = download_data(tickers, years=6, progress_cb=progress_cb)
    log.info(f"Momentum {index_name}: {len(data)} tickers descargados de {len(tickers)}")
    total = max(len(data), 1)
    signals = []

    for i, (ticker, df) in enumerate(data.items()):
        if progress_cb and i % 20 == 0:
            progress_cb(50 + int((i + 1) / total * 50), f"Momentum: {ticker}...")
        try:
            if df is None or df.empty or len(df) < 260:
                continue
            df = calc_momentum_indicators(df)
            row = df.iloc[-1]
            price = _sf(row.get('close'))
            if price is None or price < 5.0:
                continue

            vol_avg = _sf(row.get('vol_avg_20')) or 0
            roc = _sf(row.get('roc_252')) or 0
            rsi = _sf(row.get('rsi')) or 0
            adx = _sf(row.get('adx')) or 0
            sma200 = _sf(row.get('sma200')) or 0
            drawdown = _sf(row.get('drawdown_pct')) or 0

            _EURO_INDICES = {'EUROSTOXX', 'DAX', 'FTSE100', 'IBEX35', 'CAC40'}
            min_vol = 50000 if index_name in _EURO_INDICES else 500000
            if vol_avg < min_vol or roc <= 0 or rsi < 50 or adx < 20:
                continue
            if sma200 > 0 and price < sma200:
                continue

            r252 = _sf(row.get('roc_252')) or 0
            r126 = _sf(row.get('roc_126')) or 0
            r63  = _sf(row.get('roc_63'))  or 0
            r21  = _sf(row.get('roc_21'))  or 0
            score = 0.40 * r252 + 0.30 * r126 + 0.20 * r63 + 0.10 * r21

            sma50_v = _sf(row.get('sma50')) or 0
            sma200_v = _sf(row.get('sma200')) or 0

            # Stop Loss: mayor entre -10% y SMA200 (soporte dinamico)
            sl_10pct = round(price * 0.90, 2)
            sl_sma200 = round(sma200_v, 2) if sma200_v > 0 else sl_10pct
            stop_loss = max(sl_10pct, sl_sma200)  # el mas cercano protege mejor
            # Target: R:R 2:1 sobre el riesgo real
            riesgo_real = round(price - stop_loss, 2)
            target = round(price + (riesgo_real * 2), 2)
            # Distancia al maximo 52 semanas
            high_52w = _sf(df['high'].rolling(252, min_periods=60).max().iloc[-1]) or price
            dist_max = round(((price - high_52w) / high_52w) * 100, 1) if high_52w > 0 else 0

            signals.append({
                'ticker': ticker,
                'name': name_map.get(ticker, ticker),
                'score': round(score, 1),
                'pullback_actual': round(drawdown, 1),
                'sector': sector_map.get(ticker, "Desconocido"),
                'price': round(price, 2),
                # Indicadores profesionales
                'rsi': round(rsi, 1),
                'adx': round(adx, 1),
                'roc_252': round(r252, 1),
                'roc_126': round(r126, 1),
                'roc_63': round(r63, 1),
                'roc_21': round(r21, 1),
                'sma50': round(sma50_v, 2),
                'sma200': round(sma200_v, 2),
                'vol_avg': round(vol_avg, 0),
                'dist_max_52w': dist_max,
                # Plan de trading
                'stop_loss': stop_loss,
                'target': target,
                'riesgo_usd': riesgo_real,
                'beneficio_usd': round(target - price, 2),
                'ratio_rr': '1:2',
                'ytd_pct': calc_ytd_return(df),
            })
        except Exception as e:
            log.debug(f"Momentum error en {ticker}: {e}")
            continue

    signals.sort(key=lambda x: x['score'], reverse=True)
    # LIMITE FREE: maximo 3 senales
    signals = signals[:MAX_SIGNALS_PER_STRATEGY]
    log.info(f"Momentum {index_name} (Free): {len(signals)} senales (limitado a {MAX_SIGNALS_PER_STRATEGY})")
    return signals


# ============================================================================
# VOLATILIDAD POSITIVA + TRAILING STOP 23% — Listas y parámetros
# ============================================================================

# Parámetros de la estrategia
VOL_PULLBACK_MIN = -27   # -27%
VOL_PULLBACK_MAX = -19   # -19%
VOL_LOOKBACK_DAYS = 60   # Días para calcular máximo
VOL_STOP_LOSS_NORMAL = 0.12    # 12% stop loss
VOL_STOP_LOSS_ELITE = 0.15     # 15% stop loss (ELITE/ESTRELLA — más margen)
VOL_TRAILING_STOP = 0.23       # 23% trailing stop
VOL_TIME_STOP_DAYS = 60        # 60 días máximo en la operación

# Empresas con ALTA ASIMETRÍA (≥ 1.5) — del estudio de volatilidad
ALTA_ASIMETRIA = {
    'SMCI': {'asimetria': 3.79, 'rebotes_100': 17, 'confianza': 'ELITE'},
    'CVNA': {'asimetria': 3.73, 'rebotes_100': 28, 'confianza': 'ELITE'},
    'APP':  {'asimetria': 3.16, 'rebotes_100': 27, 'confianza': 'ELITE'},
    'HOOD': {'asimetria': 2.82, 'rebotes_100': 23, 'confianza': 'ELITE'},
    'PLTR': {'asimetria': 2.67, 'rebotes_100': 16, 'confianza': 'ELITE'},
    'COIN': {'asimetria': 2.23, 'rebotes_100': 17, 'confianza': 'ELITE'},
    'CEG':  {'asimetria': 2.19, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'PTON': {'asimetria': 1.99, 'rebotes_100': 10, 'confianza': 'ALTA'},
    'AVGO': {'asimetria': 1.93, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'NVDA': {'asimetria': 1.92, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'NFLX': {'asimetria': 1.92, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'TSLA': {'asimetria': 1.78, 'rebotes_100':  6, 'confianza': 'ALTA'},
    'RIVN': {'asimetria': 1.68, 'rebotes_100':  4, 'confianza': 'ALTA'},
    'NET':  {'asimetria': 1.66, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'LCID': {'asimetria': 1.56, 'rebotes_100': 11, 'confianza': 'ALTA'},
    'BKR':  {'asimetria': 1.55, 'rebotes_100':  0, 'confianza': 'ALTA'},
    'DDOG': {'asimetria': 1.53, 'rebotes_100':  0, 'confianza': 'ALTA'},
}

# Empresas CALIENTES (muchos breakouts recientes)
CALIENTES = {
    'QUBT': {'breakouts_recientes': 9, 'confianza': 'ESTRELLA'},
    'IONQ': {'breakouts_recientes': 8, 'confianza': 'ESTRELLA'},
    'RGTI': {'breakouts_recientes': 8, 'confianza': 'ESTRELLA'},
    'UPST': {'breakouts_recientes': 7, 'confianza': 'CALIENTE'},
    'PLUG': {'breakouts_recientes': 7, 'confianza': 'CALIENTE'},
    'MSTR': {'breakouts_recientes': 5, 'confianza': 'CALIENTE'},
    'AFRM': {'breakouts_recientes': 5, 'confianza': 'CALIENTE'},
    'FUTU': {'breakouts_recientes': 6, 'confianza': 'CALIENTE'},
    'BILI': {'breakouts_recientes': 6, 'confianza': 'CALIENTE'},
    'U':    {'breakouts_recientes': 6, 'confianza': 'CALIENTE'},
    'XPEV': {'breakouts_recientes': 5, 'confianza': 'CALIENTE'},
    'NIO':  {'breakouts_recientes': 5, 'confianza': 'CALIENTE'},
    'SEDG': {'breakouts_recientes': 5, 'confianza': 'CALIENTE'},
    'FSLR': {'breakouts_recientes': 4, 'confianza': 'CALIENTE'},
    'RBLX': {'breakouts_recientes': 4, 'confianza': 'CALIENTE'},
    'SOFI': {'breakouts_recientes': 4, 'confianza': 'CALIENTE'},
}

# Empresas PROHIBIDAS (asimetría < 1.0) — NUNCA OPERAR
# L9: Configurable via env var V2FREE_PROHIBITED_OVERRIDE (comma-separated tickers to REMOVE from blacklist)
_PROHIBIDAS_DEFAULT = [
    'PYPL', 'INTU', 'KDP', 'ADBE', 'ADP', 'ZM', 'CHTR', 'VRSK',
    'GILD', 'XEL', 'CPRT', 'REGN', 'CMCSA', 'KHC', 'BIIB',
    'SBUX', 'LULU', 'ILMN', 'ALGN', 'ODFL', 'GFS', 'CDW',
    'CTSH', 'GEHC', 'CSGP', 'TEAM', 'SNOW', 'OKTA', 'WBD',
]

_override_raw = os.environ.get("V2FREE_PROHIBITED_OVERRIDE", "")
_override_set = {t.strip().upper() for t in _override_raw.split(",") if t.strip()} if _override_raw else set()
PROHIBIDAS = [t for t in _PROHIBIDAS_DEFAULT if t not in _override_set]
if _override_set:
    log.info(f"PROHIBIDAS override: removed {_override_set & set(_PROHIBIDAS_DEFAULT)} from blacklist")

# Tickers operables = ALTA_ASIMETRIA + CALIENTES (sin repetidos)
TICKERS_VOLATILIDAD = list(set(list(ALTA_ASIMETRIA.keys()) + list(CALIENTES.keys())))


def _get_vol_ticker_config(ticker):
    """Configuración del ticker para la estrategia de volatilidad."""
    if ticker in ALTA_ASIMETRIA:
        cfg = ALTA_ASIMETRIA[ticker].copy()
        cfg['tipo'] = 'ALTA_ASIMETRIA'
    elif ticker in CALIENTES:
        cfg = CALIENTES[ticker].copy()
        cfg['tipo'] = 'CALIENTE'
    else:
        cfg = {'tipo': 'DESCONOCIDO', 'confianza': 'BAJA'}
    # Stop loss según confianza
    if cfg.get('confianza') in ['ELITE', 'ESTRELLA']:
        cfg['stop_loss'] = VOL_STOP_LOSS_ELITE
    else:
        cfg['stop_loss'] = VOL_STOP_LOSS_NORMAL
    return cfg


def scan_volatility(progress_cb=None, allowed_sectors=None, allowed_subsectors=None, allowed_sizes=None, allowed_themes=None):
    """
    Volatilidad Positiva + Trailing Stop 23%:
    Busca pullbacks entre -19% y -27% (desde máximo 60 días) en empresas NASDAQ
    con alta asimetría de volatilidad o empresas "calientes".

    LIMITADO a 1 señal (versión Free — Beta).
    """
    # Cargar NASDAQ para obtener sectores
    nasdaq_tickers, nasdaq_sector_map = load_nasdaq()
    log.info(f"Volatilidad: NASDAQ cargado -> {len(nasdaq_tickers)} tickers")

    # Filtrar: solo tickers que estén en NASDAQ Y en nuestras listas
    universe = [t for t in TICKERS_VOLATILIDAD
                if t in nasdaq_tickers and t not in PROHIBIDAS]

    _, metadata_map = load_sector_metadata()
    if metadata_map:
        universe = [t for t in universe if _metadata_matches(t, metadata_map, allowed_sectors, allowed_subsectors, allowed_sizes, allowed_themes)]

    log.info(f"Volatilidad: {len(universe)} tickers operables (NASDAQ ∩ listas) después de metadata")

    if not universe:
        log.warning("Volatilidad: 0 tickers operables")
        return []

    name_map = load_all_names()
    data = download_data(universe, years=2, progress_cb=progress_cb)
    log.info(f"Volatilidad: {len(data)} tickers descargados de {len(universe)}")
    total = max(len(data), 1)
    signals = []

    for i, (ticker, df) in enumerate(data.items()):
        if progress_cb and i % 5 == 0:
            progress_cb(50 + int((i + 1) / total * 50), f"Volatilidad: {ticker}...")
        try:
            if df is None or df.empty or len(df) < VOL_LOOKBACK_DAYS + 5:
                continue

            c = pd.to_numeric(df['close'], errors='coerce').ffill().bfill()
            h = pd.to_numeric(df['high'], errors='coerce').ffill().bfill()

            # Calcular drawdown desde máximo de 60 días
            rolling_max = h.rolling(window=VOL_LOOKBACK_DAYS, min_periods=1).max()
            drawdown = ((c - rolling_max) / rolling_max * 100)

            # Último valor
            last_dd = _sf(drawdown.iloc[-1])
            if last_dd is None:
                continue

            # ¿Está en la zona de pullback?
            if not (VOL_PULLBACK_MIN <= last_dd <= VOL_PULLBACK_MAX):
                continue

            price = _sf(c.iloc[-1])
            if price is None or price < 1.0:
                continue

            # Config del ticker
            tcfg = _get_vol_ticker_config(ticker)
            sl_pct = tcfg['stop_loss']
            stop_loss = round(price * (1 - sl_pct), 2)

            # Trailing stop target estimado: si sube 23% al menos, capturamos
            trailing_target = round(price * (1 + VOL_TRAILING_STOP), 2)

            riesgo_usd = round(price - stop_loss, 2)
            beneficio_usd = round(trailing_target - price, 2)

            # RSI basico para info
            delta = c.diff()
            gain = delta.where(delta > 0, 0.0).rolling(14, min_periods=1).mean()
            loss_s = (-delta.where(delta < 0, 0.0)).rolling(14, min_periods=1).mean()
            rs = gain / loss_s.replace(0, np.nan)
            rsi = (100 - (100 / (1 + rs))).fillna(50)
            rsi_val = _sf(rsi.iloc[-1]) or 50.0

            # Volumen
            v = pd.to_numeric(df['volume'], errors='coerce').fillna(0)
            vol_avg = _sf(v.rolling(20, min_periods=1).mean().iloc[-1]) or 0

            # Score: priorizar por asimetría y profundidad del pullback
            asimetria = tcfg.get('asimetria', 1.0) if ticker in ALTA_ASIMETRIA else 1.0
            depth_score = abs(last_dd) / 27.0  # normalizado 0-1 sobre el rango
            # Score compuesto: 60% asimetría + 40% profundidad
            score = round(0.60 * min(asimetria / 3.79, 1.0) + 0.40 * depth_score, 3)

            sector = nasdaq_sector_map.get(ticker, 'Desconocido')
            confianza = tcfg.get('confianza', 'BAJA')
            tipo = tcfg.get('tipo', 'DESCONOCIDO')

            signals.append({
                'ticker': ticker,
                'name': name_map.get(ticker, ticker),
                'score': score,
                'pullback_actual': round(last_dd, 1),
                'sector': sector,
                'price': round(price, 2),
                # Info volatilidad
                'asimetria': round(asimetria, 2),
                'confianza': confianza,
                'tipo': tipo,
                'rsi': round(rsi_val, 1),
                'vol_avg': round(vol_avg, 0),
                'max_60d': round(float(_sf(rolling_max.iloc[-1])), 2),
                # Plan de trading
                'stop_loss': stop_loss,
                'stop_loss_pct': round(sl_pct * 100, 0),
                'trailing_stop_pct': round(VOL_TRAILING_STOP * 100, 0),
                'target': trailing_target,
                'time_stop': VOL_TIME_STOP_DAYS,
                'riesgo_usd': riesgo_usd,
                'beneficio_usd': beneficio_usd,
                'ratio_rr': f"1:{round(beneficio_usd / riesgo_usd, 1)}" if riesgo_usd > 0 else '1:2',
            })
        except Exception as e:
            log.debug(f"Volatilidad error en {ticker}: {e}")
            continue

    signals.sort(key=lambda x: x['score'], reverse=True)
    # LIMITE FREE BETA: maximo 1 señal
    signals = signals[:MAX_SIGNALS_VOLATILITY]
    log.info(f"Volatilidad NASDAQ (Free Beta): {len(signals)} señal(es) (limitado a {MAX_SIGNALS_VOLATILITY})")
    return signals


def _build_sector_pairs_universe(min_tickers_per_sector=6, max_tickers_per_sector=10):
    """
    Construye universo de pares por sector (SP500 + NASDAQ100) usando metadata.
    Devuelve dict {sector: [tickers]} solo para sectores con tamaño suficiente.
    """
    _, metadata_map = load_sector_metadata()
    if not metadata_map:
        return {}

    valid_sources = {'SP500', 'NASDAQ100'}
    grouped = {}
    for ticker, meta in metadata_map.items():
        src = str(meta.get('source', '')).upper()
        sector = str(meta.get('sector', '')).strip()
        if src not in valid_sources or not sector:
            continue
        grouped.setdefault(sector, []).append(ticker)

    universe = {}
    for sector, tickers in grouped.items():
        uniq = sorted(list(dict.fromkeys(tickers)))
        if len(uniq) >= min_tickers_per_sector:
            universe[sector] = uniq[:max_tickers_per_sector]
    return universe


def _pair_signal_from_series(t1: str, t2: str, s1: pd.Series, s2: pd.Series, entry_z=2.0, exit_z=0.5):
    """Calcula señal de par cointegrado y devuelve dict o None."""
    aligned = pd.concat([s1.rename('a'), s2.rename('b')], axis=1).dropna()
    if len(aligned) < 220:
        return None

    aligned = aligned.tail(252)
    if len(aligned) < 180:
        return None

    # Log-precios para estabilizar varianza de la regresión del spread.
    x = np.log(aligned['a'])
    y = np.log(aligned['b'])

    try:
        beta = float(np.polyfit(y.values, x.values, 1)[0])
    except Exception:
        return None

    spread = x - beta * y
    if spread.isna().all() or len(spread) < 120:
        return None

    roll_mean = spread.rolling(60, min_periods=40).mean()
    roll_std = spread.rolling(60, min_periods=40).std()
    mu = _sf(roll_mean.iloc[-1])
    sigma = _sf(roll_std.iloc[-1])
    last_spread = _sf(spread.iloc[-1])
    if mu is None or sigma is None or last_spread is None or sigma <= 1e-8:
        return None

    zscore = (last_spread - mu) / sigma
    if abs(zscore) < entry_z:
        return None

    if abs(zscore) <= exit_z:
        action = 'HOLD'
    elif zscore > 0:
        action = 'SELL'
    else:
        action = 'BUY'

    coint_p = None
    adf_p = None
    if _STATS_MODELS_AVAILABLE and coint is not None and adfuller is not None:
        try:
            _score, pval, _ = coint(aligned['a'], aligned['b'])
            coint_p = float(pval)
        except Exception:
            coint_p = None
        try:
            adf_res = adfuller(spread.dropna().values)
            adf_p = float(adf_res[1])
        except Exception:
            adf_p = None

    # Score 0-1 combinando fuerza de desviación + calidad estadística.
    z_component = min(abs(zscore) / 3.0, 1.0)
    stat_component = 0.5
    if adf_p is not None:
        stat_component = max(0.0, min(1.0, 1.0 - adf_p))
    score = round(0.55 * z_component + 0.45 * stat_component, 3)

    price_a = float(aligned['a'].iloc[-1])
    if action == 'BUY':
        stop_loss = round(price_a * 0.97, 2)
        target = round(price_a * 1.06, 2)
    else:
        stop_loss = round(price_a * 1.03, 2)
        target = round(price_a * 0.94, 2)

    return {
        'ticker': t1,
        'pair_ticker': f"{t1}/{t2}",
        'pair_leg2': t2,
        'price': round(price_a, 2),
        'spread': round(float(last_spread), 6),
        'zscore': round(float(zscore), 3),
        'hedge_ratio': round(float(beta), 4),
        'coint_pvalue': round(coint_p, 6) if coint_p is not None else None,
        'adf_pvalue': round(adf_p, 6) if adf_p is not None else None,
        'score': score,
        'action': action,
        'stop_loss': stop_loss,
        'target': target,
        'riesgo_usd': round(abs(price_a - stop_loss), 2),
        'beneficio_usd': round(abs(target - price_a), 2),
        'ratio_rr': '1:2',
    }


def get_last_pairs_scan_meta():
    """Devuelve una copia del último contexto calculado para Pairs Trading."""
    return dict(_LAST_PAIRS_SCAN_META)


def scan_sector_pairs(progress_cb=None, entry_z=2.0, exit_z=0.5):
    """
    Pairs Trading por sector con cointegración.

    Reglas:
      - Universo: sectores de SP500 + NASDAQ100.
      - Pair selection: combinaciones intrasector.
      - Señal: entrada cuando |zscore spread| >= entry_z.
      - Salida orientativa: |zscore| <= exit_z.

    LIMITADO a 3 señales (versión Free).
    """
    global _LAST_PAIRS_SCAN_META

    if not _STATS_MODELS_AVAILABLE:
        log.warning("Pairs Trading: statsmodels no disponible; modo degradado (sin coint/adf)")

    sector_universe = _build_sector_pairs_universe()
    _LAST_PAIRS_SCAN_META = {
        'pairs_entry_z': float(entry_z),
        'pairs_exit_z': float(exit_z),
        'pairs_statsmodels_enabled': bool(_STATS_MODELS_AVAILABLE),
        'pairs_sectors': len(sector_universe),
        'pairs_universe_tickers': len({t for lst in sector_universe.values() for t in lst}),
        'pairs_tested': 0,
        'pairs_candidates': 0,
        'pairs_top_sectors': [],
        'pairs_best_pair': None,
        'pairs_best_zscore': None,
    }
    if not sector_universe:
        log.warning("Pairs Trading: universo por sector vacío")
        return []

    tickers = sorted({t for lst in sector_universe.values() for t in lst})
    if progress_cb:
        progress_cb(10, f"Pairs: descargando {len(tickers)} tickers...")
    data = download_data(tickers, years=2, progress_cb=progress_cb)
    if not data:
        return []

    name_map = load_all_names()
    candidates = []
    sector_hit_counter = {}

    sectors = sorted(sector_universe.items(), key=lambda kv: len(kv[1]), reverse=True)
    total = max(len(sectors), 1)
    for i, (sector, sec_tickers) in enumerate(sectors):
        if progress_cb:
            pct = 50 + int(((i + 1) / total) * 45)
            progress_cb(pct, f"Pairs: analizando sector {sector}...")

        # Limita coste: máximo 12 pares por sector.
        tested = 0
        for t1, t2 in combinations(sec_tickers, 2):
            if tested >= 12:
                break
            d1 = data.get(t1)
            d2 = data.get(t2)
            if d1 is None or d2 is None or d1.empty or d2.empty:
                continue
            s1 = pd.to_numeric(d1.set_index('date')['close'], errors='coerce').dropna()
            s2 = pd.to_numeric(d2.set_index('date')['close'], errors='coerce').dropna()
            if len(s1) < 220 or len(s2) < 220:
                continue

            sig = _pair_signal_from_series(t1, t2, s1, s2, entry_z=entry_z, exit_z=exit_z)
            tested += 1
            _LAST_PAIRS_SCAN_META['pairs_tested'] = int(_LAST_PAIRS_SCAN_META.get('pairs_tested', 0)) + 1
            if sig is None:
                continue

            sig['name'] = f"{name_map.get(t1, t1)} / {name_map.get(t2, t2)}"
            sig['sector'] = sector
            candidates.append(sig)
            sector_hit_counter[sector] = sector_hit_counter.get(sector, 0) + 1
            _LAST_PAIRS_SCAN_META['pairs_candidates'] = len(candidates)

    if not candidates:
        _LAST_PAIRS_SCAN_META['pairs_top_sectors'] = []
        log.info("Pairs Trading: 0 pares en señal")
        return []

    candidates.sort(key=lambda x: (abs(x.get('zscore', 0)), x.get('score', 0)), reverse=True)
    signals = candidates[:MAX_SIGNALS_PAIRS]
    top_sectors = [
        {'sector': sector, 'count': count}
        for sector, count in sorted(sector_hit_counter.items(), key=lambda item: item[1], reverse=True)[:3]
    ]
    _LAST_PAIRS_SCAN_META.update({
        'pairs_top_sectors': top_sectors,
        'pairs_best_pair': signals[0].get('pair_ticker') if signals else None,
        'pairs_best_zscore': abs(float(signals[0].get('zscore', 0))) if signals else None,
        'pairs_selected': len(signals),
    })
    log.info(f"Pairs Trading Sector (Free): {len(signals)} señales (limitado a {MAX_SIGNALS_PAIRS})")
    return signals


# ============================================================================
# FUERZA RELATIVA — ETFs sectoriales + por país → universo de empresas
# ============================================================================

# ETF → (categoría de index para load_tickers, filtro_sector_opcional)
# Sector ETFs filtran empresas del índice por sector; country ETFs usan el índice completo
_ETF_UNIVERSE_MAP = {
    # Sector ETFs (EE.UU.)
    'XLK':  ('SP500',     'Technology'),
    'XLE':  ('SP500',     'Energy'),
    'XLF':  ('SP500',     'Financials'),
    'XLV':  ('SP500',     'Health'),
    'XLI':  ('SP500',     'Industrials'),
    'XLC':  ('SP500',     'Communication'),
    'XLY':  ('SP500',     'Consumer Discretionary'),
    'XLP':  ('SP500',     'Consumer Staples'),
    'XLB':  ('SP500',     'Materials'),
    'XLU':  ('SP500',     'Utilities'),
    'XLRE': ('SP500',     'Real Estate'),
    'SOXX': ('NASDAQ',    'Technology'),   # Semiconductor ETF → NASDAQ tech universe
    # Country / Index ETFs
    'SPY':  ('SP500',     None),
    'QQQ':  ('NASDAQ',    None),
    'EWG':  ('DAX',       None),
    'EWQ':  ('CAC40',     None),
    'EWU':  ('FTSE100',   None),
    'EWP':  ('IBEX35',    None),
    'EZU':  ('EUROSTOXX', None),
}


def _calculate_index_rs(close_series):
    """Score RS ponderado 40/30/20/10 sobre ROC 252/126/63/21 días."""
    n = len(close_series)
    if n < 22:
        return None

    def roc(days):
        d = min(days, n - 1)
        prev = float(close_series.iloc[-1 - d])
        curr = float(close_series.iloc[-1])
        return (curr - prev) / prev if prev != 0 else 0.0

    return 0.40 * roc(252) + 0.30 * roc(126) + 0.20 * roc(63) + 0.10 * roc(21)


def _get_top_etf_universe(progress_cb=None):
    """
    Calcula RS para todos los ETFs de _ETF_UNIVERSE_MAP y devuelve el universo
    de empresas del ETF con mayor fuerza relativa.

    Returns:
        etf_ticker   : str  — ETF ganador (ej. 'XLK')
        etf_label    : str  — Nombre descriptivo (ej. 'XLK · Technology (SP500)')
        tickers      : list — Tickers de las empresas del universo
        sector_map   : dict — {ticker: sector}
        rs_score     : float
    """
    try:
        from price_store import load_ticker as _ps_load
        _use_cache = True
    except ImportError:
        _use_cache = False

    if progress_cb:
        progress_cb(0, f"Calculando RS de {len(_ETF_UNIVERSE_MAP)} ETFs...")

    best_etf = None
    best_rs  = -999.0

    for etf_ticker in _ETF_UNIVERSE_MAP:
        try:
            df_etf = _ps_load(etf_ticker) if _use_cache else None
            if df_etf is None or df_etf.empty:
                df_etf = yf.download(etf_ticker, period='2y', progress=False, auto_adjust=True)
            if df_etf is None or df_etf.empty:
                continue
            close = (df_etf['Close'].dropna()
                     if 'Close' in df_etf.columns
                     else df_etf.iloc[:, 0].dropna())
            rs = _calculate_index_rs(close)
            if rs is not None and rs > best_rs:
                best_rs  = rs
                best_etf = etf_ticker
        except Exception as e:
            log.debug(f"ETF RS error {etf_ticker}: {e}")

    if best_etf is None:
        log.error("FR: no se pudo calcular RS para ningún ETF")
        return None, 'Desconocido', [], {}, 0.0

    index_cat, sector_filter = _ETF_UNIVERSE_MAP[best_etf]
    tickers_all, sector_map_all = load_tickers(index_cat)

    # Filtrar por sector si el ETF es sectorial
    if sector_filter:
        tickers = [t for t in tickers_all
                   if sector_filter.lower() in sector_map_all.get(t, '').lower()]
        sector_map = {t: sector_map_all.get(t, sector_filter) for t in tickers}
        # Si el filtro no devuelve nada (sector no en metadatos) usar todo el índice
        if not tickers:
            tickers, sector_map = tickers_all, sector_map_all
    else:
        tickers, sector_map = tickers_all, sector_map_all

    tag = f"{sector_filter} · " if sector_filter else ''
    etf_label = f"{best_etf} — {tag}{index_cat} (RS={best_rs:.4f})"
    log.info(f"FR: Top ETF → {etf_label}, {len(tickers)} empresas")
    return best_etf, etf_label, tickers, sector_map, best_rs


def _fr_load_data(tickers, etf_label, progress_cb=None):
    """Descarga/lee precios para el universo FR y devuelve data dict."""
    if progress_cb:
        progress_cb(20, f"Cargando {len(tickers)} empresas de {etf_label}...")
    name_map = load_all_names()
    data = download_data(tickers, years=5, progress_cb=progress_cb)
    log.info(f"FR: {len(data)}/{len(tickers)} empresas con datos")
    return data, name_map


# ─── Los 3 botones de Fuerza Relativa ─────────────────────────────────────────

def scan_fr_pbs(progress_cb=None):
    """
    FR — PBS-BKS:
      1. Calcula RS de todos los ETFs (sectoriales + países).
      2. Toma el ETF con mayor RS → universo de sus empresas.
      3. Aplica PBS-BKS → devuelve top 3 empresas.
    """
    best_etf, etf_label, tickers, sector_map, rs_score = _get_top_etf_universe(progress_cb)
    if not tickers:
        return []
    if progress_cb:
        progress_cb(15, f"ETF seleccionado: {best_etf} — analizando PBS...")
    data, name_map = _fr_load_data(tickers, etf_label, progress_cb)
    if progress_cb:
        progress_cb(70, f"PBS sobre {len(data)} empresas...")
    signals = _scan_pbs_on_universe(data, sector_map, name_map, [etf_label])
    log.info(f"FR-PBS ({best_etf}): {len(signals)} señales")
    return signals


def scan_fr_momentum(progress_cb=None):
    """
    FR — Momentum:
      1. Calcula RS de todos los ETFs (sectoriales + países).
      2. Toma el ETF con mayor RS → universo de sus empresas.
      3. Aplica Momentum → devuelve top 3 empresas.
    """
    best_etf, etf_label, tickers, sector_map, rs_score = _get_top_etf_universe(progress_cb)
    if not tickers:
        return []
    if progress_cb:
        progress_cb(15, f"ETF seleccionado: {best_etf} — analizando Momentum...")
    data, name_map = _fr_load_data(tickers, etf_label, progress_cb)
    if progress_cb:
        progress_cb(70, f"Momentum sobre {len(data)} empresas...")
    signals = _scan_momentum_on_universe(data, sector_map, name_map, [etf_label])
    log.info(f"FR-Momentum ({best_etf}): {len(signals)} señales")
    return signals


def scan_fr_asimetria(progress_cb=None):
    """
    FR — Asimetría:
      1. Calcula RS de todos los ETFs (sectoriales + países).
      2. Toma el ETF con mayor RS → universo de sus empresas.
      3. Aplica Asimetría de retornos → devuelve top 3 empresas.
    """
    best_etf, etf_label, tickers, sector_map, rs_score = _get_top_etf_universe(progress_cb)
    if not tickers:
        return []
    if progress_cb:
        progress_cb(15, f"ETF seleccionado: {best_etf} — analizando Asimetría...")
    data, name_map = _fr_load_data(tickers, etf_label, progress_cb)
    if progress_cb:
        progress_cb(70, f"Asimetría sobre {len(data)} empresas...")
    signals = _scan_asymmetry_on_universe(data, sector_map, name_map, [etf_label])
    log.info(f"FR-Asimetria ({best_etf}): {len(signals)} señales")
    return signals


def _scan_pbs_on_universe(data, sector_map, name_map, source_indices, max_signals=3):
    """Lógica PBS sobre universo pre-cargado. Devuelve top N señales."""
    results = []
    for ticker, df in data.items():
        try:
            if df is None or df.empty or len(df) < 260:
                continue
            df = calc_pbs_indicators(df)
            idx = len(df) - 1
            row = df.iloc[idx]

            drawdown = _sf(row.get('drawdown_pct'))
            if drawdown is None or not (-25 <= drawdown <= -8):
                continue

            close_val  = _sf(row.get('close'))
            sma50_val  = _sf(row.get('sma50'))
            sma200_val = _sf(row.get('sma200'))
            if close_val is None or sma50_val is None or sma200_val is None:
                continue
            if not (close_val > sma200_val and sma50_val > sma200_val):
                continue

            hist      = _pbs_historical_metrics(df, idx)
            vol_score = _sf(row.get('volume_score')) or 0.0
            atr14_r   = _sf(row.get('atr14_ratio')) or 0.01
            volume    = _sf(row.get('volume')) or 0.0
            avg_vol   = _sf(row.get('avg_volume_20d')) or 1.0
            vol_ratio = volume / avg_vol if avg_vol > 0 else 0.0
            sector    = sector_map.get(ticker, source_indices[0] if source_indices else 'Global')

            opp = {
                'ticker': ticker, 'current_price': close_val,
                'pullback_actual': {'pullback': True, 'depth': drawdown / 100.0},
                'sector': sector, 'pullback_history': hist,
                'volume_score': vol_score, 'atr14_ratio': atr14_r,
            }
            row_dict = row.to_dict()
            patterns = [name for name, fn in PATTERN_CHECKS if fn(row_dict)]
            if not patterns and drawdown <= -12 and vol_ratio >= 0.8:
                patterns.append("Base")
            if not patterns:
                continue

            score = confidence_score_ext(opp)
            if score < 0.40:
                continue

            rsi_val    = _sf(row.get('rsi_14'))     or 50.0
            stop_loss  = round(float(close_val) * 0.90, 2)
            target     = round(float(close_val) * 1.20, 2)
            riesgo_usd = round(float(close_val) - stop_loss, 2)

            results.append({
                'ticker':       ticker,
                'name':         name_map.get(ticker, ticker),
                'score':        score,
                'pullback_actual': round(drawdown, 1),
                'sector':       sector,
                'patterns':     ','.join(patterns),
                'price':        round(float(close_val), 2),
                'rsi':          round(rsi_val, 1),
                'stop_loss':    stop_loss,
                'target':       target,
                'riesgo_usd':   riesgo_usd,
                'beneficio_usd': round(target - float(close_val), 2),
                'ratio_rr':     '1:2',
                'fr_strategy':  'PBS-BKS',
                'fr_indices':   ', '.join(source_indices),
            })
        except Exception as e:
            log.debug(f"FR-PBS error {ticker}: {e}")
    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:max_signals]


def _scan_momentum_on_universe(data, sector_map, name_map, source_indices, max_signals=3):
    """Lógica Momentum sobre universo pre-cargado. Devuelve top N señales."""
    results = []
    for ticker, df in data.items():
        try:
            if df is None or df.empty or len(df) < 260:
                continue
            df = calc_momentum_indicators(df)
            row = df.iloc[-1]
            price = _sf(row.get('close'))
            if price is None or price < 1.0:
                continue

            vol_avg  = _sf(row.get('vol_avg_20')) or 0
            roc_v    = _sf(row.get('roc_252'))    or 0
            rsi      = _sf(row.get('rsi'))         or 0
            adx      = _sf(row.get('adx'))         or 0
            sma200   = _sf(row.get('sma200'))       or 0
            drawdown = _sf(row.get('drawdown_pct')) or 0

            sector  = sector_map.get(ticker, 'Global')
            _euro_k = ('DAX', 'FTSE', 'IBEX', 'CAC', 'EURO', 'MIB', 'SX5E')
            is_euro = any(k in sector for k in _euro_k)
            min_vol = 50000 if is_euro else 500000

            if vol_avg < min_vol or roc_v <= 0 or rsi < 50 or adx < 20:
                continue
            if sma200 > 0 and price < sma200:
                continue

            r252  = _sf(row.get('roc_252')) or 0
            r126  = _sf(row.get('roc_126')) or 0
            r63   = _sf(row.get('roc_63'))  or 0
            r21   = _sf(row.get('roc_21'))  or 0
            score = 0.40 * r252 + 0.30 * r126 + 0.20 * r63 + 0.10 * r21

            sl_10     = round(price * 0.90, 2)
            sl_sma    = round(sma200, 2) if sma200 > 0 else sl_10
            stop_loss = max(sl_10, sl_sma)
            riesgo    = round(price - stop_loss, 2)
            target    = round(price + riesgo * 2, 2)

            results.append({
                'ticker':       ticker,
                'name':         name_map.get(ticker, ticker),
                'score':        round(score, 1),
                'pullback_actual': round(drawdown, 1),
                'sector':       sector,
                'price':        round(price, 2),
                'rsi':          round(rsi, 1),
                'adx':          round(adx, 1),
                'roc_252':      round(r252, 1),
                'stop_loss':    stop_loss,
                'target':       target,
                'riesgo_usd':   riesgo,
                'beneficio_usd': round(target - price, 2),
                'ratio_rr':     '1:2',
                'fr_strategy':  'Momentum',
                'fr_indices':   ', '.join(source_indices),
            })
        except Exception as e:
            log.debug(f"FR-Momentum error {ticker}: {e}")
    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:max_signals]


def _scan_asymmetry_on_universe(data, sector_map, name_map, source_indices, max_signals=3):
    """Asimetría positiva de retornos sobre universo pre-cargado. Devuelve top N señales."""
    results = []
    for ticker, df in data.items():
        try:
            if df is None or df.empty or len(df) < 60:
                continue
            df = calc_asymmetry_indicators(df)
            row = df.iloc[-1]
            price = _sf(row.get('close'))
            if price is None or price < 1.0:
                continue

            asymmetry = _sf(row.get('asymmetry')) or 0.0
            up_freq   = _sf(row.get('up_freq'))   or 0.5
            roc_252   = _sf(row.get('roc_252'))   or 0.0
            rsi       = _sf(row.get('rsi'))        or 50.0
            sma200    = _sf(row.get('sma200'))     or 0.0
            avg_up    = _sf(row.get('avg_up'))     or 0.0
            avg_down  = _sf(row.get('avg_down'))   or 0.0

            if asymmetry < 1.0 or roc_252 <= 0:
                continue
            if sma200 > 0 and price < sma200:
                continue

            score  = asymmetry * (0.5 + up_freq)
            sector = sector_map.get(ticker, source_indices[0] if source_indices else 'Global')
            stop_loss = round(price * 0.90, 2)
            target    = round(price * 1.20, 2)

            results.append({
                'ticker':       ticker,
                'name':         name_map.get(ticker, ticker),
                'score':        round(score, 3),
                'pullback_actual': round(roc_252, 1),
                'sector':       sector,
                'price':        round(price, 2),
                'rsi':          round(rsi, 1),
                'asymmetry':    round(asymmetry, 3),
                'up_freq':      round(up_freq * 100, 1),
                'avg_up_pct':   round(avg_up * 100, 2),
                'avg_down_pct': round(avg_down * 100, 2),
                'stop_loss':    stop_loss,
                'target':       target,
                'riesgo_usd':   round(price - stop_loss, 2),
                'beneficio_usd': round(target - price, 2),
                'ratio_rr':     '1:2',
                'fr_strategy':  'Asimetría',
                'fr_indices':   ', '.join(source_indices),
            })
        except Exception as e:
            log.debug(f"FR-Asimetria error {ticker}: {e}")
    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:max_signals]


def _scan_relative_strength_legacy(progress_cb=None):
    """
    DEPRECATED — usar scan_fr_pbs / scan_fr_momentum / scan_fr_asimetria.
    Se conserva temporalmente para compatibilidad; no se expone en STRATEGY_MAP.
    """
    if progress_cb:
        progress_cb(0, "Calculando fuerza relativa de índices...")

    # ── Paso 1: leer índices disponibles ──────────────────────────────────────
    indices_path = _find_csv('universe_indices.csv')
    if not indices_path:
        log.error("FR: universe_indices.csv no encontrado")
        return []

    try:
        indices_df = pd.read_csv(indices_path, dtype=str, on_bad_lines='skip')
    except Exception as e:
        log.error(f"FR: error leyendo universe_indices.csv: {e}")
        return []

    tradeable = [
        {'ticker': str(row.get('ticker', '')).strip(), 'name': str(row.get('name', '')).strip()}
        for _, row in indices_df.iterrows()
        if str(row.get('ticker', '')).strip() in _INDEX_TO_CATEGORY
    ]

    if not tradeable:
        log.error("FR: ningún índice mapeado")
        return []

    log.info(f"FR Global: {len(tradeable)} índices candidatos")
    if progress_cb:
        progress_cb(5, f"Descargando {len(tradeable)} índices...")

    # ── Paso 2: RS de cada índice ──────────────────────────────────────────
    try:
        from price_store import load_ticker as _ps_load
        _use_cache = True
    except ImportError:
        _use_cache = False

    index_scores = {}
    for idx_info in tradeable:
        t = idx_info['ticker']
        try:
            df_idx = _ps_load(t) if _use_cache else None
            if df_idx is None or df_idx.empty:
                df_idx = yf.download(t, period='2y', progress=False, auto_adjust=True)
            if df_idx is None or df_idx.empty:
                continue
            close = df_idx['Close'].dropna() if 'Close' in df_idx.columns else df_idx.iloc[:, 0].dropna()
            rs = _calculate_index_rs(close)
            if rs is not None:
                index_scores[t] = {
                    'name':     idx_info['name'],
                    'category': _INDEX_TO_CATEGORY[t],
                    'rs_score': round(rs, 4),
                }
        except Exception as e:
            log.debug(f"FR: RS error {t}: {e}")

    if not index_scores:
        log.error("FR: sin datos de índices")
        return []

    # ── Paso 3: top 3 ─────────────────────────────────────────────────────
    top3 = sorted(index_scores.items(), key=lambda x: x[1]['rs_score'], reverse=True)[:3]
    top3_names = [v['name'] for _, v in top3]
    log.info(f"FR Global: top 3 → {[(v['name'], v['rs_score']) for _, v in top3]}")
    if progress_cb:
        progress_cb(15, f"Top 3: {', '.join(top3_names)}")

    # ── Paso 4: empresas de los 3 índices ──────────────────────────────────
    all_tickers: list = []
    company_sector_map: dict = {}

    for idx_ticker, idx_info in top3:
        tickers, smap = load_tickers(idx_info['category'])
        log.info(f"FR: {idx_info['name']}: {len(tickers)} empresas")
        for t in tickers:
            if t not in company_sector_map:
                all_tickers.append(t)
                company_sector_map[t] = f"{smap.get(t, idx_info['category'])} [{idx_info['name']}]"

    all_tickers = list(dict.fromkeys(all_tickers))
    log.info(f"FR Global: {len(all_tickers)} empresas únicas totales")
    if progress_cb:
        progress_cb(20, f"Cargando {len(all_tickers)} empresas...")

    # ── Paso 5: descargar/leer precios ────────────────────────────────────
    name_map = load_all_names()
    data = download_data(all_tickers, years=5, progress_cb=progress_cb)
    log.info(f"FR Global: {len(data)}/{len(all_tickers)} empresas con datos")
    if progress_cb:
        progress_cb(60, f"Analizando {len(data)} empresas (3 estrategias)...")

    # ── Paso 6: 3 estrategias ─────────────────────────────────────────────
    pbs_signals = _scan_pbs_on_universe(data, company_sector_map, name_map, top3_names)
    if progress_cb:
        progress_cb(74, "Momentum FR...")
    mom_signals = _scan_momentum_on_universe(data, company_sector_map, name_map, top3_names)
    if progress_cb:
        progress_cb(87, "Asimetría FR...")
    asy_signals = _scan_asymmetry_on_universe(data, company_sector_map, name_map, top3_names)
    if progress_cb:
        progress_cb(97, "Combinando señales...")

    all_signals = pbs_signals + mom_signals + asy_signals
    log.info(
        f"FR Global: PBS={len(pbs_signals)}, Momentum={len(mom_signals)}, "
        f"Asimetría={len(asy_signals)} → total={len(all_signals)}"
    )
    return all_signals


# ============================================================================
# SCAN DISPATCHER
# ============================================================================

STRATEGY_MAP = {
    'PBS-BKS Normal':           lambda cb: scan_pbs(['SP500', 'NASDAQ'], cb),
    'Momentum SP500':           lambda cb: scan_momentum('SP500', cb),
    'Momentum NASDAQ':          lambda cb: scan_momentum('NASDAQ', cb),
    'Momentum EUROSTOXX':       lambda cb: scan_momentum('EUROSTOXX', cb),
    'Volatilidad NASDAQ':       lambda cb: scan_volatility(cb),
    'Momentum DAX':             lambda cb: scan_momentum('DAX', cb),
    'Momentum FTSE100':         lambda cb: scan_momentum('FTSE100', cb),
    'Momentum Ibex35':          lambda cb: scan_momentum('IBEX35', cb),
    'Momentum CAC40':           lambda cb: scan_momentum('CAC40', cb),
    'FR — PBS-BKS':             lambda cb: scan_fr_pbs(cb),
    'FR — Momentum':            lambda cb: scan_fr_momentum(cb),
    'FR — Asimetría':           lambda cb: scan_fr_asimetria(cb),
    'Pairs Trading Sector':     lambda cb: scan_sector_pairs(cb),
}

STRATEGIES = list(STRATEGY_MAP.keys())


def run_scan(strategy_name, progress_cb=None):
    """Ejecuta un escaneo por nombre de estrategia."""
    fn = STRATEGY_MAP.get(strategy_name)
    if fn is None:
        raise ValueError(f"Estrategia desconocida: {strategy_name}")
    return fn(progress_cb)


def run_all_scans(progress_cb=None):
    """
    Ejecuta TODOS los escaneos y devuelve resultados combinados.
    Orden: PBS → Momentum × 5 → Volatilidad → FR Global → Pairs.
    """
    all_signals = {}

    # PBS-BKS
    all_signals['PBS-BKS Normal'] = scan_pbs(progress_cb=progress_cb)[:MAX_SIGNALS_PER_STRATEGY]

    # Momentum × 5 índices
    for index_name, label in [
        ('SP500',     'Momentum SP500'),
        ('NASDAQ',    'Momentum NASDAQ'),
        ('EUROSTOXX', 'Momentum EUROSTOXX'),
        ('DAX',       'Momentum DAX'),
        ('FTSE100',   'Momentum FTSE100'),
        ('IBEX35',    'Momentum Ibex35'),
        ('CAC40',     'Momentum CAC40'),
    ]:
        try:
            all_signals[label] = scan_momentum(index_name, progress_cb=progress_cb)[:MAX_SIGNALS_PER_STRATEGY]
        except Exception as e:
            log.warning(f"run_all_scans: {label} error: {e}")
            all_signals[label] = []

    # Volatilidad NASDAQ
    all_signals['Volatilidad NASDAQ'] = scan_volatility(progress_cb=progress_cb)[:MAX_SIGNALS_VOLATILITY]

    # Fuerza Relativa — 3 estrategias independientes
    for fr_name, fr_fn in [
        ('FR — PBS-BKS',  scan_fr_pbs),
        ('FR — Momentum', scan_fr_momentum),
        ('FR — Asimetría', scan_fr_asimetria),
    ]:
        try:
            all_signals[fr_name] = fr_fn(progress_cb=progress_cb)
        except Exception as e:
            log.warning(f'run_all_scans: {fr_name} error: {e}')
            all_signals[fr_name] = []

    # Pairs Trading Sector
    try:
        all_signals['Pairs Trading Sector'] = scan_sector_pairs(progress_cb=progress_cb)
    except Exception as e:
        log.warning(f'run_all_scans: Pairs Trading Sector error: {e}')
        all_signals['Pairs Trading Sector'] = []

    total = sum(len(v) for v in all_signals.values())
    log.info(f"Scan completo: {total} señales en {len(all_signals)} estrategias")
    return all_signals
