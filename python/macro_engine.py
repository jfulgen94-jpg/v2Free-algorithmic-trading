"""
macro_engine.py — Análisis macroeconómico para selección sectorial.

Flujo completo:
  1. fetch_macro_signals()  → descarga 8 ETF proxy (TLT,TIP,HYG,IEI,UUP,XLE,GLD,^VIX)
                              → señales: rates / inflation / liquidity / dollar / energy / vix / gold
  2. score_macro_sectors()  → aplica 13 reglas sobre los 11 sectores GICS
                              → lista ordenada por puntuación
  3. Para los 3 sectores top:
       _load_sector_universe() → SP500 + NASDAQ100 filtrados por sector GICS
  4. Una estrategia técnica por botón:
       scan_macro_pbs()       → PBS-BKS   → 3 señales × 3 sectores = 9 totales
       scan_macro_momentum()  → Momentum  → 3 señales × 3 sectores = 9 totales
       scan_macro_asimetria() → Asimetría → 3 señales × 3 sectores = 9 totales

Señales macro:
  TLT  : precio sube → yields bajan → rates 'falling' vs 'rising'
  TIP/IEI spread: TIP > IEI → inflación 'high' vs 'low'
  HYG/IEI spread: HYG > IEI → crédito barato → 'risk_on' vs 'risk_off'
  UUP  : ROC63 > 0 → dólar 'strong' vs 'weak'
  XLE  : ROC63 > 0 → energía 'rising' vs 'falling'
  ^VIX : nivel > 25 → 'high', < 15 → 'low', else → 'normal'
  GLD  : ROC63 > 0 → oro 'rising' (safe haven / geopolitics) vs 'falling'
"""

import os
import time
import logging

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)

# ── Proxy ETFs para señales macro ─────────────────────────────────────────────
_MACRO_PROXIES = [
    'TLT',    # Bonos 20Y: precio sube → yields bajan → rates falling
    'TIP',    # TIPS: refleja inflación real esperada
    'IEI',    # Bonos IG 3-7Y: denominador spread de crédito
    'HYG',    # High Yield: HYG superior a IEI → liquidez / riesgo ON
    'UUP',    # Dollar bull ETF (proxy DXY)
    'XLE',    # Sector Energía
    'GLD',    # Oro: safe haven / estrés geopolítico
    '^VIX',   # Volatilidad implícita CBOE
]

_MACRO_CACHE_TTL = 3600  # segundos — refresca señales cada 1 hora
_macro_cache: dict = {'ts': 0.0, 'signals': None}

# ── Sectores GICS disponibles en SP500 ────────────────────────────────────────
_GICS_SECTORS = [
    'Information Technology',
    'Health Care',
    'Financials',
    'Consumer Discretionary',
    'Consumer Staples',
    'Industrials',
    'Communication Services',
    'Energy',
    'Materials',
    'Real Estate',
    'Utilities',
]

# SP500 usa nombres GICS estándar; NASDAQ100 usa nombres propios distintos
# Solo se mapean los que difieren entre los dos índices
_GICS_TO_NASDAQ = {
    'Information Technology': 'Technology',
    'Materials':              'Basic Materials',
    'Communication Services': 'Telecommunications',
}

# ── Matriz de puntuación sectorial ────────────────────────────────────────────
# Clave: (tipo_señal, valor_señal)  →  {sector: delta_score}
# Reglas basadas en relaciones macro/sector documentadas en la literatura financiera
_SCORE_MATRIX: dict = {

    # ─── Tipos de interés ────────────────────────────────────────────────────
    ('rates', 'falling'): {
        'Information Technology': +3,  # Descuento flujos futuros mejora con tipos bajos
        'Consumer Discretionary': +2,  # Crédito al consumo más barato
        'Real Estate':            +2,  # REIT y hipotecas se benefician
        'Communication Services': +1,
        'Utilities':              +1,  # Sectores bond-proxy suben con tipos bajos
        'Financials':             -1,  # Compresión margen de interés
    },
    ('rates', 'rising'): {
        'Financials':             +3,  # Margen de interés se amplía
        'Energy':                 +1,  # Correlación histórica positiva
        'Materials':              +1,
        'Real Estate':            -3,  # REIT muy sensible a types altos
        'Utilities':              -2,  # Bond-proxy penalizado
        'Information Technology': -1,  # Compresión múltiplos growth
        'Consumer Discretionary': -1,
    },

    # ─── Inflación ───────────────────────────────────────────────────────────
    ('inflation', 'high'): {
        'Energy':                 +3,  # Commodity pricing power directo
        'Materials':              +2,  # Fijación de precios en commodities
        'Financials':             +1,  # Yield curve steepening
        'Information Technology': -2,  # Múltiplos comprimidos
        'Consumer Discretionary': -1,  # Erosión poder adquisitivo
        'Real Estate':            -1,
    },
    ('inflation', 'low'): {
        'Information Technology': +2,
        'Consumer Discretionary': +1,
        'Health Care':            +1,
        'Real Estate':            +1,
        'Utilities':              +1,
    },

    # ─── Liquidez / apetito por riesgo ───────────────────────────────────────
    ('liquidity', 'risk_on'): {
        'Information Technology': +3,  # Flujos a activos de riesgo
        'Consumer Discretionary': +2,
        'Industrials':            +2,
        'Materials':              +1,
        'Communication Services': +1,
        'Financials':             +1,
    },
    ('liquidity', 'risk_off'): {
        'Consumer Staples':       +3,  # Defensivos en flight to safety
        'Health Care':            +2,
        'Utilities':              +2,
        'Information Technology': -3,
        'Consumer Discretionary': -2,
        'Industrials':            -1,
    },

    # ─── Dólar ───────────────────────────────────────────────────────────────
    ('dollar', 'strong'): {
        'Financials':             +1,  # Sector doméstico beneficiado
        'Health Care':            +1,
        'Consumer Staples':       +1,
        'Materials':              -2,  # Commodities cotizados en USD → bajan
        'Energy':                 -1,
    },
    ('dollar', 'weak'): {
        'Materials':              +3,  # Dólar débil impulsa commodities
        'Energy':                 +2,
        'Information Technology': +1,  # Ingresos internacionales al alza
        'Consumer Staples':       -1,
    },

    # ─── Energía ─────────────────────────────────────────────────────────────
    ('energy', 'rising'): {
        'Energy':                 +3,
        'Materials':              +1,  # Correlación con petróleo
        'Industrials':            +1,
    },
    ('energy', 'falling'): {
        'Consumer Discretionary': +1,  # Reducción costes transporte → más gasto
        'Consumer Staples':       +1,
        'Information Technology': +1,
    },

    # ─── Volatilidad (VIX) ───────────────────────────────────────────────────
    ('vix', 'high'): {
        'Consumer Staples':       +3,  # Defensivos en alta volatilidad
        'Health Care':            +2,
        'Utilities':              +2,
        'Information Technology': -2,  # Growth penalizado
        'Consumer Discretionary': -2,
    },
    ('vix', 'normal'): {},  # Sin impacto específico
    ('vix', 'low'): {
        'Information Technology': +2,  # Baja volatilidad favorece growth
        'Consumer Discretionary': +2,
        'Industrials':            +1,
        'Financials':             +1,
    },

    # ─── Oro / safe haven / geopolítica ──────────────────────────────────────
    ('gold', 'rising'): {
        'Materials':              +2,  # Mineras de oro dentro del sector
        'Energy':                 +1,  # Correlación en regímenes de incertidumbre
        'Utilities':              +1,
        'Consumer Staples':       +1,
    },
    ('gold', 'falling'): {
        'Information Technology': +1,  # Rotación hacia riesgo
        'Consumer Discretionary': +1,
    },
}


# ── Helpers de cálculo ────────────────────────────────────────────────────────

def _roc(close: pd.Series, days: int) -> float:
    """ROC de N días sobre serie de precios de cierre."""
    n = len(close)
    if n < days + 1:
        return 0.0
    prev = float(close.iloc[-1 - min(days, n - 1)])
    curr = float(close.iloc[-1])
    return (curr - prev) / prev if prev != 0 else 0.0


# ── Descarga y cálculo de señales macro ───────────────────────────────────────

def fetch_macro_signals(force: bool = False) -> dict:
    """
    Descarga los ETF proxy via yfinance y calcula señales macro binarias.
    Cachea el resultado durante _MACRO_CACHE_TTL segundos.

    Returns dict con las siguientes claves:
        rates      : 'falling' | 'rising'
        inflation  : 'high'    | 'low'
        liquidity  : 'risk_on' | 'risk_off'
        dollar     : 'strong'  | 'weak'
        energy     : 'rising'  | 'falling'
        vix        : 'high'    | 'normal'  | 'low'
        gold       : 'rising'  | 'falling'
    """
    global _macro_cache
    now = time.time()
    if (not force
            and _macro_cache['signals']
            and (now - _macro_cache['ts']) < _MACRO_CACHE_TTL):
        log.debug("Macro: usando caché de señales (%.0f s)", now - _macro_cache['ts'])
        return _macro_cache['signals']

    log.info("Macro: descargando %d ETF proxy...", len(_MACRO_PROXIES))

    # Descarga individual para máxima robustez (evita problemas MultiIndex)
    raw: dict = {}
    for ticker in _MACRO_PROXIES:
        try:
            df = yf.download(ticker, period='1y', progress=False, auto_adjust=True)
            if df is not None and not df.empty:
                close_col = (df['Close']
                             if 'Close' in df.columns
                             else df.iloc[:, 0])
                s = close_col.dropna()
                if isinstance(s, pd.DataFrame):
                    s = s.iloc[:, 0]
                s = s.squeeze()
                if hasattr(s, '__len__') and len(s) > 20:
                    raw[ticker] = s
        except Exception as e:
            log.debug("Macro proxy %s error: %s", ticker, e)

    log.info("Macro: datos disponibles para: %s", list(raw.keys()))

    signals: dict = {}

    # ── Tipos de interés (TLT) ────────────────────────────────────────────────
    if 'TLT' in raw:
        signals['rates'] = 'falling' if _roc(raw['TLT'], 63) > 0 else 'rising'
    else:
        signals['rates'] = 'rising'  # Conservador: asumir tipos al alza

    # ── Inflación (spread TIP - IEI) ──────────────────────────────────────────
    # TIP tiene duración + inflación; IEI solo duración → diferencia ≈ expectativas inflación
    if 'TIP' in raw and 'IEI' in raw:
        spread = _roc(raw['TIP'], 63) - _roc(raw['IEI'], 63)
        signals['inflation'] = 'high' if spread > 0.005 else 'low'
    elif 'TIP' in raw:
        signals['inflation'] = 'high' if _roc(raw['TIP'], 63) > 0 else 'low'
    else:
        signals['inflation'] = 'low'

    # ── Liquidez / riesgo (spread HYG - IEI) ─────────────────────────────────
    # HYG outperforming IEI → spreads de crédito estrechos → risk ON → liquidez abundante
    if 'HYG' in raw and 'IEI' in raw:
        spread = _roc(raw['HYG'], 63) - _roc(raw['IEI'], 63)
        signals['liquidity'] = 'risk_on' if spread > 0.002 else 'risk_off'
    elif 'HYG' in raw:
        signals['liquidity'] = 'risk_on' if _roc(raw['HYG'], 63) > 0 else 'risk_off'
    else:
        signals['liquidity'] = 'risk_off'

    # ── Dólar (UUP) ───────────────────────────────────────────────────────────
    if 'UUP' in raw:
        signals['dollar'] = 'strong' if _roc(raw['UUP'], 63) > 0 else 'weak'
    else:
        signals['dollar'] = 'weak'

    # ── Energía (XLE) ─────────────────────────────────────────────────────────
    if 'XLE' in raw:
        signals['energy'] = 'rising' if _roc(raw['XLE'], 63) > 0 else 'falling'
    else:
        signals['energy'] = 'falling'

    # ── Volatilidad (^VIX — nivel absoluto) ───────────────────────────────────
    if '^VIX' in raw:
        vix_now = float(raw['^VIX'].iloc[-1])
        signals['vix'] = 'high' if vix_now > 25 else ('low' if vix_now < 15 else 'normal')
        log.info("Macro: VIX actual = %.1f → '%s'", vix_now, signals['vix'])
    else:
        signals['vix'] = 'normal'

    # ── Oro / safe haven (GLD) ────────────────────────────────────────────────
    if 'GLD' in raw:
        signals['gold'] = 'rising' if _roc(raw['GLD'], 63) > 0 else 'falling'
    else:
        signals['gold'] = 'falling'

    log.info("Macro signals calculadas: %s", signals)
    _macro_cache.update({'ts': now, 'signals': signals})
    return signals


# ── Puntuación de sectores ────────────────────────────────────────────────────

def score_macro_sectors(signals: dict) -> list:
    """
    Aplica _SCORE_MATRIX a las señales para puntuar los 11 sectores GICS.

    Returns:
        Lista ordenada de (sector_name: str, score: int, reasons: list[str])
        de mayor puntuación a menor.
    """
    scores: dict  = {s: 0  for s in _GICS_SECTORS}
    reasons: dict = {s: [] for s in _GICS_SECTORS}

    signal_pairs = [
        ('rates',     signals.get('rates',     'rising')),
        ('inflation', signals.get('inflation', 'low')),
        ('liquidity', signals.get('liquidity', 'risk_off')),
        ('dollar',    signals.get('dollar',    'weak')),
        ('energy',    signals.get('energy',    'falling')),
        ('vix',       signals.get('vix',       'normal')),
        ('gold',      signals.get('gold',      'falling')),
    ]

    for sig_type, sig_val in signal_pairs:
        deltas = _SCORE_MATRIX.get((sig_type, sig_val), {})
        for sector, delta in deltas.items():
            if sector in scores:
                scores[sector] += delta
                sign = '+' if delta > 0 else ''
                reasons[sector].append(f"{sig_type}={sig_val}({sign}{delta})")

    ranked = sorted(
        [(s, scores[s], reasons[s]) for s in _GICS_SECTORS],
        key=lambda x: x[1],
        reverse=True,
    )
    return ranked


# ── Carga del universo de empresas por sector ─────────────────────────────────

def _load_sector_universe(gics_sector: str) -> tuple:
    """
    Carga SP500 + NASDAQ100 tickers filtrados por sector GICS.

    Args:
        gics_sector: nombre exacto del sector GICS (ej. 'Information Technology')

    Returns:
        (tickers: list[str], sector_map: dict{ticker: gics_sector})
    """
    base = os.path.dirname(os.path.abspath(__file__))
    tickers: list  = []
    sector_map: dict = {}

    # ── SP500 (columna 'GICS Sector') ─────────────────────────────────────────
    sp500_path = os.path.join(base, 'TICKERS_SP500.csv')
    try:
        df = pd.read_csv(sp500_path, dtype=str)
        filtered = df[df['GICS Sector'].fillna('') == gics_sector]
        for _, row in filtered.iterrows():
            t = str(row['Symbol']).strip()
            if t and t not in sector_map:
                tickers.append(t)
                sector_map[t] = gics_sector
    except Exception as e:
        log.warning("Macro: error leyendo SP500 para '%s': %s", gics_sector, e)

    # ── NASDAQ100 (columna 'Sector', nombres propios) ─────────────────────────
    nasdaq_path = os.path.join(base, 'TICKERS_NASDAQ100.csv')
    nasdaq_sector = _GICS_TO_NASDAQ.get(gics_sector, gics_sector)
    try:
        df = pd.read_csv(nasdaq_path, dtype=str)
        filtered = df[df['Sector'].fillna('') == nasdaq_sector]
        for _, row in filtered.iterrows():
            t = str(row['Ticker']).strip()
            if t and t not in sector_map:
                tickers.append(t)
                sector_map[t] = gics_sector
    except Exception as e:
        log.warning(
            "Macro: error leyendo NASDAQ para '%s'/'%s': %s",
            gics_sector, nasdaq_sector, e,
        )

    log.info("Macro: sector '%s' → %d empresas", gics_sector, len(tickers))
    return tickers, sector_map


# ── Núcleo del scan macro ─────────────────────────────────────────────────────

def _run_macro_scan(strategy: str, progress_cb=None) -> list:
    """
    Flujo compartido por los 3 botones macro.

    Args:
        strategy : 'PBS' | 'Momentum' | 'Asimetría'
        progress_cb: callable(pct: int, msg: str) | None

    Returns:
        Lista de señales técnicas — hasta 9 (3 sectores × 3 empresas).
    """
    # Importación local para evitar circular import (macro_engine ← core_scanner)
    from core_scanner import (                           # noqa: PLC0415
        download_data,
        load_all_names,
        _scan_pbs_on_universe,
        _scan_momentum_on_universe,
        _scan_asymmetry_on_universe,
    )

    scan_fn_map = {
        'PBS':       _scan_pbs_on_universe,
        'Momentum':  _scan_momentum_on_universe,
        'Asimetría': _scan_asymmetry_on_universe,
    }
    scan_fn = scan_fn_map[strategy]

    # ── 1: Señales macro ──────────────────────────────────────────────────────
    if progress_cb:
        progress_cb(0, "Analizando condiciones macroeconómicas (ETF proxy)...")
    signals = fetch_macro_signals()
    log.info("Macro-%s: señales = %s", strategy, signals)

    # ── 2: Puntuación y top 3 sectores ───────────────────────────────────────
    if progress_cb:
        progress_cb(12, "Seleccionando sectores favorables según macro...")
    ranked = score_macro_sectors(signals)
    top3   = ranked[:3]
    top_names = [r[0] for r in top3]
    log.info(
        "Macro-%s: top 3 sectores → %s",
        strategy,
        [(n, s) for n, s, _ in top3],
    )
    if progress_cb:
        progress_cb(18, f"Sectores: {', '.join(top_names)}")

    # ── 3: Escaneo técnico sector a sector ───────────────────────────────────
    name_map = load_all_names()
    all_results: list = []
    progress_starts = [25, 52, 78]

    for i, (sector_name, sector_score, reasons) in enumerate(top3):
        if progress_cb:
            progress_cb(progress_starts[i], f"Sector {i+1}/3: {sector_name}...")
        log.info(
            "Macro-%s: analizando '%s' (score=%+d) | razones: %s",
            strategy, sector_name, sector_score, reasons[:4],
        )

        tickers, s_map = _load_sector_universe(sector_name)
        if not tickers:
            log.warning("Macro: sector '%s' sin empresas — omitido", sector_name)
            continue

        data = download_data(tickers, years=5, progress_cb=None)
        log.info(
            "Macro: '%s' → %d/%d empresas con datos",
            sector_name, len(data), len(tickers),
        )

        source_label = f"Macro·{sector_name} (score={sector_score:+d})"
        results = scan_fn(data, s_map, name_map, [source_label], max_signals=3)

        # Añadir contexto macro a cada señal (campos extra, pasados a través de _normalize_signal)
        for r in results:
            r['macro_sector'] = sector_name
            r['macro_score']  = sector_score

        all_results.extend(results)

    if progress_cb:
        progress_cb(97, f"Macro-{strategy}: {len(all_results)} señales ({len(top3)} sectores)")

    log.info("Macro-%s: %d señales totales", strategy, len(all_results))
    return all_results


# ── Los 3 botones Macro ───────────────────────────────────────────────────────

def scan_macro_pbs(progress_cb=None) -> list:
    """
    Macro — PBS-BKS:
      1. Señales macro → top 3 sectores GICS.
      2. SP500 + NASDAQ filtrados por sector → PBS-BKS → 3 por sector.
      Devuelve hasta 9 señales (3 sectores × 3 empresas).
    """
    return _run_macro_scan('PBS', progress_cb)


def scan_macro_momentum(progress_cb=None) -> list:
    """
    Macro — Momentum:
      1. Señales macro → top 3 sectores GICS.
      2. SP500 + NASDAQ filtrados por sector → Momentum → 3 por sector.
      Devuelve hasta 9 señales (3 sectores × 3 empresas).
    """
    return _run_macro_scan('Momentum', progress_cb)


def scan_macro_asimetria(progress_cb=None) -> list:
    """
    Macro — Asimetría:
      1. Señales macro → top 3 sectores GICS.
      2. SP500 + NASDAQ filtrados por sector → Asimetría → 3 por sector.
      Devuelve hasta 9 señales (3 sectores × 3 empresas).
    """
    return _run_macro_scan('Asimetría', progress_cb)
