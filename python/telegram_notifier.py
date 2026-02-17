"""
================================================================================
TELEGRAM NOTIFIER v2Free — Envio de alertas por Telegram
================================================================================
Formato Free: nombre completo, ticker, puntuacion, pullback actual, sector.
Sin registro requerido. Lee config.json para bot_token y chat_id.
================================================================================
"""

import json
import os
import sys
import logging
import urllib.request
import urllib.parse
import base64
from datetime import datetime

log = logging.getLogger("v2free_telegram")

# ============================================================================
# BOT TOKEN (ofuscado — no modificar)
# ============================================================================
_TK_DATA = "TgFwRAoCegBDHVkALwgGHTRVfj5/fBRhFVYgcTwEWTMQfBQmZgQxdAxcDTc4JQ=="
_TK_KEY  = "v2Fr33B0t$cAnN3r"

def _get_bot_token():
    """Decodifica el token interno — uso exclusivo del sistema."""
    try:
        k = _TK_KEY.encode()
        d = base64.b64decode(_TK_DATA)
        return bytes([b ^ k[i % len(k)] for i, b in enumerate(d)]).decode()
    except Exception:
        return ""

if getattr(sys, 'frozen', False):
    _BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    _SCRIPT_DIR = os.path.dirname(sys.executable)
else:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    _BUNDLE_DIR = _SCRIPT_DIR

# ============================================================================
# CONFIG
# ============================================================================

def _find_config():
    candidates = [
        os.path.join(_SCRIPT_DIR, 'config.json'),
        os.path.join(_BUNDLE_DIR, 'config.json'),
        os.path.join(_SCRIPT_DIR, '..', '..', 'config.json'),
    ]
    for p in candidates:
        ap = os.path.abspath(p)
        if os.path.isfile(ap):
            return ap
    return None


def load_config(config_path=None):
    if config_path is None:
        config_path = _find_config()
    if config_path is None or not os.path.isfile(config_path):
        log.warning("config.json no encontrado")
        return {'telegram_enabled': False}
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        return cfg
    except Exception as e:
        log.error(f"Error leyendo config.json: {e}")
        return {'telegram_enabled': False}


def save_config(cfg, config_path=None):
    if config_path is None:
        config_path = _find_config()
        if config_path is None:
            config_path = os.path.join(_SCRIPT_DIR, 'config.json')
    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    log.info(f"Config guardada en {config_path}")


# ============================================================================
# ENVIO DE MENSAJES
# ============================================================================

def send_telegram(text, bot_token=None, chat_id=None, config_path=None):
    cfg = load_config(config_path)
    if not cfg.get('telegram_enabled', False):
        log.info("Telegram desactivado en config.json")
        return False

    # Token siempre interno (ofuscado) — no se lee de config
    bot_token = _get_bot_token()
    chat_id = chat_id or cfg.get('telegram_chat_id', '')

    if not bot_token or not chat_id:
        log.warning("Faltan credenciales de Telegram (configura tu Chat ID)")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        'chat_id': chat_id,
        'text': text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
    }

    try:
        data = urllib.parse.urlencode(payload).encode('utf-8')
        req = urllib.request.Request(url, data=data, method='POST')
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
            if result.get('ok'):
                log.info("Mensaje Telegram enviado OK")
                return True
            else:
                log.error(f"Telegram API error: {result}")
                return False
    except Exception as e:
        log.error(f"Error enviando Telegram: {e}")
        return False


# ============================================================================
# FORMATEO DE SENALES v2Free
# ============================================================================

def format_pbs_signals(signals):
    """
    Formato profesional PBS-BKS:
    Datos completos de analista + plan de trading.
    """
    if not signals:
        return "📊 <b>PBS-BKS Normal (v2Free)</b>\n\nSin señales hoy."
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"📊 <b>PBS-BKS Normal (v2Free)</b> — {now}\n",
        f"<b>{len(signals)} señal(es) encontrada(s):</b>\n",
    ]
    for s in signals:
        name = s.get('name', s['ticker'])
        lines.append(
            f"──────────────────────────────\n"
            f"▶ <b>{name}</b> ({s['ticker']})\n"
            f"  🏷 Sector: {s['sector']}\n"
            f"  🔹 Precio: ${s['price']} | SMA200: ${s.get('sma200', '-')}\n"
            f"  📊 Score: <b>{s['score']:.3f}</b> | Patrones: {s.get('patterns', '-')}\n"
            f"  📉 Pullback: {s['pullback_actual']}% | RSI: {s.get('rsi', '-')}\n"
            f"  📈 MACD: {s.get('macd', '-')} | Stoch: {s.get('stochastic', '-')}\n"
            f"  🔊 RVOL: {s.get('rvol', '-')}x | ATR: {s.get('atr_pct', '-')}%\n"
            f"  ── Plan de Trading ──\n"
            f"  🟢 Entrada: ${s['price']}\n"
            f"  🔴 Stop Loss: ${s.get('stop_loss', '-')} (-10%)\n"
            f"  🎯 Target: ${s.get('target', '-')} (+20%)\n"
            f"  ⚖ R:R {s.get('ratio_rr', '1:2')} | Riesgo: ${s.get('riesgo_usd', '-')} | Benef: ${s.get('beneficio_usd', '-')}"
        )
    lines.append("\n<i>v2Free — Versión gratuita (máx. 3 señales/estrategia)</i>")
    lines.append("<i>⚠ No es asesoramiento financiero. Opera bajo tu responsabilidad.</i>")
    return "\n".join(lines)


def format_momentum_signals(signals, index_name='SP500'):
    """
    Formato profesional Momentum:
    ROC multi-periodo + indicadores de tendencia + plan de trading.
    """
    if not signals:
        return f"🚀 <b>Momentum {index_name} (v2Free)</b>\n\nSin señales hoy."
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"🚀 <b>Momentum {index_name} (v2Free)</b> — {now}\n",
        f"<b>Top {len(signals)} señal(es):</b>\n",
    ]
    for i, s in enumerate(signals, 1):
        name = s.get('name', s['ticker'])
        lines.append(
            f"──────────────────────────────\n"
            f"{i}. <b>{name}</b> ({s['ticker']})\n"
            f"  🏷 Sector: {s['sector']}\n"
            f"  🔹 Precio: ${s['price']} | SMA200: ${s.get('sma200', '-')}\n"
            f"  📊 Score: <b>{s['score']}</b> | RSI: {s.get('rsi', '-')} | ADX: {s.get('adx', '-')}\n"
            f"  📈 ROC: 12m={s.get('roc_252', '-')}% | 6m={s.get('roc_126', '-')}%\n"
            f"       3m={s.get('roc_63', '-')}% | 1m={s.get('roc_21', '-')}%\n"
            f"  📉 Dist. máx 52w: {s.get('dist_max_52w', '-')}%\n"
            f"  ── Plan de Trading ──\n"
            f"  🟢 Entrada: ${s['price']}\n"
            f"  🔴 Stop Loss: ${s.get('stop_loss', '-')}\n"
            f"  🎯 Target: ${s.get('target', '-')}\n"
            f"  ⚖ R:R {s.get('ratio_rr', '1:2')} | Riesgo: ${s.get('riesgo_usd', '-')} | Benef: ${s.get('beneficio_usd', '-')}"
        )
    lines.append("\n<i>v2Free — Versión gratuita (máx. 3 señales/estrategia)</i>")
    lines.append("<i>⚠ No es asesoramiento financiero. Opera bajo tu responsabilidad.</i>")
    return "\n".join(lines)


def format_volatility_signals(signals):
    """
    Formato profesional Volatilidad NASDAQ:
    Asimetría, pullback, trailing stop 23%, time stop 60 días.
    """
    if not signals:
        return "⚡ <b>Volatilidad NASDAQ (v2Free Beta)</b>\n\nSin señales hoy."
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"⚡ <b>Volatilidad NASDAQ (v2Free Beta)</b> — {now}\n",
        f"<b>{len(signals)} señal(es) encontrada(s):</b>\n",
    ]
    for s in signals:
        name = s.get('name', s['ticker'])
        confianza = s.get('confianza', '?')
        tipo = s.get('tipo', '?')
        lines.append(
            f"──────────────────────────────\n"
            f"▶ <b>{name}</b> ({s['ticker']})\n"
            f"  🏷 Sector: {s.get('sector', '-')}\n"
            f"  🔹 Precio: ${s['price']} | Máx 60d: ${s.get('max_60d', '-')}\n"
            f"  📊 Score: <b>{s['score']:.3f}</b> | Asimetría: {s.get('asimetria', '-')}\n"
            f"  📉 Pullback: {s['pullback_actual']}% | RSI: {s.get('rsi', '-')}\n"
            f"  🏅 Confianza: <b>{confianza}</b> | Tipo: {tipo}\n"
            f"  ── Plan de Trading ──\n"
            f"  🟢 Entrada: ${s['price']}\n"
            f"  🔴 Stop Loss: ${s.get('stop_loss', '-')} (-{s.get('stop_loss_pct', '12')}%)\n"
            f"  📈 Trailing Stop: {s.get('trailing_stop_pct', 23)}%\n"
            f"  ⏰ Time Stop: {s.get('time_stop', 60)} días\n"
            f"  🎯 Target: ${s.get('target', '-')}\n"
            f"  ⚖ R:R {s.get('ratio_rr', '1:2')} | Riesgo: ${s.get('riesgo_usd', '-')} | Benef: ${s.get('beneficio_usd', '-')}"
        )
    lines.append("\n<i>v2Free — Volatilidad NASDAQ Beta (máx. 1 señal)</i>")
    lines.append("<i>⚠ No es asesoramiento financiero. Opera bajo tu responsabilidad.</i>")
    return "\n".join(lines)


def format_signals(strategy_name, signals):
    """Formatea senales segun la estrategia."""
    if strategy_name == 'PBS-BKS Normal':
        return format_pbs_signals(signals)
    elif strategy_name.startswith('Volatilidad'):
        return format_volatility_signals(signals)
    elif strategy_name.startswith('Momentum'):
        idx = strategy_name.split(' ', 1)[1] if ' ' in strategy_name else 'SP500'
        return format_momentum_signals(signals, idx)
    else:
        return f"Estrategia {strategy_name}: {len(signals)} señales"


def format_all_signals(all_signals: dict):
    """
    Formatea TODAS las señales de todas las estrategias en un solo mensaje.
    all_signals = {'PBS-BKS Normal': [...], 'Momentum SP500': [...]}
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total = sum(len(v) for v in all_signals.values())
    lines = [
        f"🔔 <b>v2Free — Resumen Diario</b> — {now}\n",
        f"<b>Total: {total} señal(es)</b>\n",
        "─" * 30,
    ]

    for strat_name, signals in all_signals.items():
        lines.append(f"\n{format_signals(strat_name, signals)}")
        lines.append("")

    lines.append("─" * 30)
    lines.append("<i>v2Free — Versión gratuita</i>")
    return "\n".join(lines)


# ============================================================================
# ENVIO COMPLETO
# ============================================================================

def notify_scan_results(strategy_name, signals, config_path=None):
    text = format_signals(strategy_name, signals)
    return send_telegram(text, config_path=config_path)


def notify_all_results(all_signals: dict, config_path=None):
    """Envia todas las senales combinadas en un solo mensaje."""
    text = format_all_signals(all_signals)
    return send_telegram(text, config_path=config_path)


def test_connection(bot_token=None, chat_id=None, config_path=None):
    """Prueba la conexión — el token siempre es el interno."""
    cfg = load_config(config_path)
    chat_id = chat_id or cfg.get('telegram_chat_id', '')
    if not chat_id:
        log.warning("Chat ID no configurado")
        return False
    token = _get_bot_token()
    msg = "✅ <b>v2Free Trading Scanner</b>\n\nConexión Telegram verificada correctamente."
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {'chat_id': chat_id, 'text': msg, 'parse_mode': 'HTML'}
    try:
        data = urllib.parse.urlencode(payload).encode('utf-8')
        req = urllib.request.Request(url, data=data, method='POST')
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
            return result.get('ok', False)
    except Exception as e:
        log.error(f"Error test Telegram: {e}")
        return False
