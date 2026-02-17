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

import pandas as pd
import numpy as np
import yfinance as yf
import os
import sys
import logging
from datetime import datetime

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
for _csv_check in ['TICKERS_SP500.csv', 'TICKERS_NASDAQ100.csv', 'TICKER_EUROSTOXX.csv']:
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


def load_sp500_names() -> dict:
    """Devuelve {ticker: company_name} del SP500."""
    p = _find_csv('TICKERS_SP500.csv')
    if p:
        df = pd.read_csv(p)
        return dict(zip(df['Symbol'], df['Security']))
    return {}


def load_nasdaq():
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
    p = _find_csv('TICKERS_NASDAQ100.csv')
    if p:
        df = pd.read_csv(p)
        return dict(zip(df['Ticker'], df['Company']))
    return {}


def load_eurostoxx():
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


def load_all_names() -> dict:
    """Carga todos los nombres de empresa de los 3 indices."""
    names: dict = {}
    names.update(load_sp500_names())
    names.update(load_nasdaq_names())
    names.update(load_eurostoxx_names())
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
    loaders = {'SP500': load_sp500, 'NASDAQ': load_nasdaq, 'EUROSTOXX': load_eurostoxx}
    loader = loaders.get(index_name)
    if loader:
        return loader()
    return [], {}


# ============================================================================
# DESCARGA DE DATOS
# ============================================================================

# ============================================================================
# DESCARGA DE DATOS  —  M3: Batch download via yf.download(list)
# ============================================================================

_BATCH_SIZE = 50  # tickers per yfinance batch call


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
    Descarga datos OHLCV de Yahoo Finance en BATCH (M3).
    Usa yf.download(lista) para descargar ~50 tickers por llamada
    en vez de 600+ llamadas individuales.
    Devuelve dict { ticker: DataFrame }.
    """
    end = pd.Timestamp.now('UTC').normalize()
    start = end - pd.Timedelta(days=365 * years + 30)
    data = {}
    total = max(len(universe), 1)

    for batch_start in range(0, len(universe), _BATCH_SIZE):
        batch = universe[batch_start:batch_start + _BATCH_SIZE]
        batch_num = batch_start // _BATCH_SIZE + 1
        if progress_cb:
            progress_cb(int(batch_start / total * 50),
                        f"Descargando batch {batch_num} ({len(batch)} tickers)...")

        try:
            if len(batch) == 1:
                raw = yf.download(batch[0], start=start, end=end,
                                  interval="1d", progress=False)
                ndf = _normalize_df(raw)
                if ndf is not None:
                    data[batch[0]] = ndf
            else:
                raw = yf.download(batch, start=start, end=end,
                                  interval="1d", progress=False,
                                  group_by='ticker', threads=True)
                if raw is None or raw.empty:
                    continue
                for ticker in batch:
                    try:
                        if isinstance(raw.columns, pd.MultiIndex):
                            levels = raw.columns.get_level_values(0).unique()
                            if ticker not in levels:
                                continue
                            tdf = raw[ticker].copy().dropna(how='all')
                        else:
                            # Fallback: single-ticker shape returned
                            tdf = raw.copy()
                        ndf = _normalize_df(tdf)
                        if ndf is not None:
                            data[ticker] = ndf
                    except Exception as e:
                        log.debug(f"Error procesando {ticker} del batch: {e}")
        except Exception as e:
            # Fallback: download individually on batch failure
            log.warning(f"Batch {batch_num} failed ({e}), falling back to individual downloads")
            for ticker in batch:
                try:
                    single = yf.download(ticker, start=start, end=end,
                                         interval="1d", progress=False)
                    ndf = _normalize_df(single)
                    if ndf is not None:
                        data[ticker] = ndf
                except Exception:
                    pass

    if progress_cb:
        progress_cb(50, f"Descargados {len(data)} de {total} tickers")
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
# SCANS — devuelven lista de dicts (limitadas a MAX_SIGNALS_PER_STRATEGY)
# ============================================================================

def scan_pbs(indexes=None, progress_cb=None):
    """
    PBS-BKS Normal: pullback -8% a -25%, tendencia alcista, patrones, score >= 0.40.
    LIMITADO a 3 mejores senales (version Free).
    Devuelve [{'ticker','name','score','pullback_actual','sector'}, ...]
    """
    if indexes is None:
        indexes = ['SP500', 'NASDAQ']

    all_tickers = []
    sector_map = {}
    for idx in indexes:
        t, s = load_tickers(idx)
        log.info(f"PBS: indice {idx} -> {len(t)} tickers cargados")
        all_tickers.extend(t)
        sector_map.update(s)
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
            })
        except Exception as e:
            log.debug(f"PBS error en {ticker}: {e}")
            continue

    results.sort(key=lambda x: x['score'], reverse=True)
    # LIMITE FREE: maximo 3 senales
    results = results[:MAX_SIGNALS_PER_STRATEGY]
    log.info(f"PBS scan (Free): {len(results)} senales (limitado a {MAX_SIGNALS_PER_STRATEGY})")
    return results


def scan_momentum(index_name='SP500', progress_cb=None):
    """
    Momentum Puro: ROC > 0, RSI > 50, ADX > 20, price > SMA200.
    LIMITADO a 3 mejores senales (version Free).
    """
    tickers, sector_map = load_tickers(index_name)
    log.info(f"Momentum {index_name}: {len(tickers)} tickers cargados")
    if not tickers:
        log.error(f"Momentum {index_name}: 0 tickers! CSV no encontrado.")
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

            min_vol = 50000 if index_name == "EUROSTOXX" else 500000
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


def scan_volatility(progress_cb=None):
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
    log.info(f"Volatilidad: {len(universe)} tickers operables (NASDAQ ∩ listas)")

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


# ============================================================================
# SCAN DISPATCHER
# ============================================================================

STRATEGY_MAP = {
    'PBS-BKS Normal':       lambda cb: scan_pbs(['SP500', 'NASDAQ'], cb),
    'Momentum SP500':       lambda cb: scan_momentum('SP500', cb),
    'Momentum NASDAQ':      lambda cb: scan_momentum('NASDAQ', cb),
    'Momentum EUROSTOXX':   lambda cb: scan_momentum('EUROSTOXX', cb),
    'Volatilidad NASDAQ':   lambda cb: scan_volatility(cb),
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
    Ejecuta TODOS los escaneos (PBS + Momentum SP500 + Volatilidad NASDAQ)
    y devuelve resultados combinados, respetando el limite total de MAX_SIGNALS_DAILY_TOTAL.
    """
    all_signals = {}
    total_count = 0

    # PBS-BKS
    pbs = scan_pbs(progress_cb=progress_cb)
    remaining = MAX_SIGNALS_DAILY_TOTAL - total_count
    pbs = pbs[:min(MAX_SIGNALS_PER_STRATEGY, remaining)]
    all_signals['PBS-BKS Normal'] = pbs
    total_count += len(pbs)

    # Momentum SP500
    if total_count < MAX_SIGNALS_DAILY_TOTAL:
        mom = scan_momentum('SP500', progress_cb=progress_cb)
        remaining = MAX_SIGNALS_DAILY_TOTAL - total_count
        mom = mom[:min(MAX_SIGNALS_PER_STRATEGY, remaining)]
        all_signals['Momentum SP500'] = mom
        total_count += len(mom)

    # Volatilidad NASDAQ
    if total_count < MAX_SIGNALS_DAILY_TOTAL:
        vol = scan_volatility(progress_cb=progress_cb)
        remaining = MAX_SIGNALS_DAILY_TOTAL - total_count
        vol = vol[:min(MAX_SIGNALS_VOLATILITY, remaining)]
        all_signals['Volatilidad NASDAQ'] = vol
        total_count += len(vol)

    log.info(f"Scan completo (Free): {total_count} senales totales")
    return all_signals
