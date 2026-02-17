"""
================================================================================
SCHEDULER v2Free — Programador de escaneos periodicos
================================================================================
Gestiona tareas programadas para la version Free.
Soporta: ejecucion diaria automatica, Telegram, CSV.
Puede funcionar con GUI abierto o como servicio headless.
================================================================================
"""

import threading
import time
import json
import os
import sys
import csv
import logging
from datetime import datetime, timedelta

log = logging.getLogger("v2free_scheduler")

if getattr(sys, 'frozen', False):
    _BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    _SCRIPT_DIR = os.path.dirname(sys.executable)
else:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    _BUNDLE_DIR = _SCRIPT_DIR

# ============================================================================
# INTERVALOS SOPORTADOS
# ============================================================================

INTERVALS = {
    'Cada 2 horas':  2 * 3600,
    'Cada 4 horas':  4 * 3600,
    'Diario':        24 * 3600,
    'Cada 2 dias':   2 * 24 * 3600,
    'Cada 3 dias':   3 * 24 * 3600,
    'Semanal':       7 * 24 * 3600,
}

# ============================================================================
# SCHEDULED TASK
# ============================================================================

class ScheduledTask:
    """Representa una tarea de escaneo programada."""

    def __init__(self, strategy_name, interval_name,
                 telegram_alert=True, export_csv=True,
                 csv_dir=None):
        self.strategy_name = strategy_name
        self.interval_name = interval_name
        self.interval_secs = INTERVALS.get(interval_name, 24 * 3600)
        self.telegram_alert = telegram_alert
        self.export_csv = export_csv
        self.csv_dir = csv_dir or _SCRIPT_DIR
        self.enabled = True
        self.last_run = None
        self.next_run = None
        self.last_results = []
        self.run_count = 0

    def to_dict(self):
        return {
            'strategy_name': self.strategy_name,
            'interval_name': self.interval_name,
            'telegram_alert': self.telegram_alert,
            'export_csv': self.export_csv,
            'csv_dir': self.csv_dir,
            'enabled': self.enabled,
            'last_run': self.last_run.isoformat() if self.last_run else None,
            'run_count': self.run_count,
        }

    @classmethod
    def from_dict(cls, d):
        task = cls(
            d['strategy_name'], d['interval_name'],
            d.get('telegram_alert', True), d.get('export_csv', True),
            d.get('csv_dir'),
        )
        task.enabled = d.get('enabled', True)
        task.run_count = d.get('run_count', 0)
        if d.get('last_run'):
            try:
                task.last_run = datetime.fromisoformat(d['last_run'])
            except Exception:
                pass
        return task

    def is_due(self):
        if not self.enabled:
            return False
        if self.last_run is None:
            return True
        return datetime.now() >= self.last_run + timedelta(seconds=self.interval_secs)

    def __repr__(self):
        return f"<Task {self.strategy_name} / {self.interval_name} / enabled={self.enabled}>"


# ============================================================================
# CSV EXPORT — Formato v2Free
# ============================================================================

# Columnas del CSV Free — Formato profesional de analista
CSV_COLUMNS_PBS = [
    'Empresa', 'Ticker', 'Sector', 'Precio', 'Score',
    'Pullback_%', 'RSI_14', 'MACD', 'RVOL_20d', 'ATR_%', 'Stochastic_K',
    'SMA50', 'SMA200', 'Patrones',
    'Stop_Loss', 'Target', 'Riesgo_$', 'Beneficio_$', 'R:R'
]
CSV_COLUMNS_MOMENTUM = [
    'Empresa', 'Ticker', 'Sector', 'Precio', 'Score',
    'Pullback_%', 'RSI_14', 'ADX',
    'ROC_12m_%', 'ROC_6m_%', 'ROC_3m_%', 'ROC_1m_%',
    'SMA50', 'SMA200', 'Dist_Max_52w_%', 'Vol_Avg_20d',
    'Stop_Loss', 'Target', 'Riesgo_$', 'Beneficio_$', 'R:R'
]
CSV_COLUMNS_VOLATILITY = [
    'Empresa', 'Ticker', 'Sector', 'Precio', 'Score',
    'Pullback_%', 'Asimetria', 'Confianza', 'Tipo',
    'RSI_14', 'Vol_Avg_20d', 'Max_60d',
    'Stop_Loss', 'Stop_Loss_%', 'Trailing_Stop_%', 'Time_Stop_dias',
    'Target', 'Riesgo_$', 'Beneficio_$', 'R:R'
]


def export_signals_csv(strategy_name, signals, csv_dir=None):
    """
    Exporta senales a CSV con formato v2Free:
    nombre completo, ticker, puntuacion, pullback actual, sector.
    """
    if not signals:
        return None
    csv_dir = csv_dir or _SCRIPT_DIR
    os.makedirs(csv_dir, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    strategy_slug = strategy_name.replace(' ', '_').replace('-', '_')
    filename = f"v2free_{strategy_slug}_{ts}.csv"
    filepath = os.path.join(csv_dir, filename)

    try:
        if 'PBS' in strategy_name:
            columns = CSV_COLUMNS_PBS
            rows = []
            for s in signals:
                rows.append({
                    'Empresa': s.get('name', s['ticker']),
                    'Ticker': s['ticker'],
                    'Sector': s['sector'],
                    'Precio': s.get('price', ''),
                    'Score': s['score'],
                    'Pullback_%': f"{s['pullback_actual']}%",
                    'RSI_14': s.get('rsi', ''),
                    'MACD': s.get('macd', ''),
                    'RVOL_20d': s.get('rvol', ''),
                    'ATR_%': s.get('atr_pct', ''),
                    'Stochastic_K': s.get('stochastic', ''),
                    'SMA50': s.get('sma50', ''),
                    'SMA200': s.get('sma200', ''),
                    'Patrones': s.get('patterns', ''),
                    'Stop_Loss': s.get('stop_loss', ''),
                    'Target': s.get('target', ''),
                    'Riesgo_$': s.get('riesgo_usd', ''),
                    'Beneficio_$': s.get('beneficio_usd', ''),
                    'R:R': s.get('ratio_rr', '1:2'),
                })
        elif 'Volatilidad' in strategy_name:
            columns = CSV_COLUMNS_VOLATILITY
            rows = []
            for s in signals:
                rows.append({
                    'Empresa': s.get('name', s['ticker']),
                    'Ticker': s['ticker'],
                    'Sector': s.get('sector', ''),
                    'Precio': s.get('price', ''),
                    'Score': s['score'],
                    'Pullback_%': f"{s['pullback_actual']}%",
                    'Asimetria': s.get('asimetria', ''),
                    'Confianza': s.get('confianza', ''),
                    'Tipo': s.get('tipo', ''),
                    'RSI_14': s.get('rsi', ''),
                    'Vol_Avg_20d': s.get('vol_avg', ''),
                    'Max_60d': s.get('max_60d', ''),
                    'Stop_Loss': s.get('stop_loss', ''),
                    'Stop_Loss_%': f"{s.get('stop_loss_pct', '')}%",
                    'Trailing_Stop_%': f"{s.get('trailing_stop_pct', 23)}%",
                    'Time_Stop_dias': s.get('time_stop', 60),
                    'Target': s.get('target', ''),
                    'Riesgo_$': s.get('riesgo_usd', ''),
                    'Beneficio_$': s.get('beneficio_usd', ''),
                    'R:R': s.get('ratio_rr', '1:2'),
                })
        else:
            columns = CSV_COLUMNS_MOMENTUM
            rows = []
            for s in signals:
                rows.append({
                    'Empresa': s.get('name', s['ticker']),
                    'Ticker': s['ticker'],
                    'Sector': s['sector'],
                    'Precio': s.get('price', ''),
                    'Score': s['score'],
                    'Pullback_%': f"{s['pullback_actual']}%",
                    'RSI_14': s.get('rsi', ''),
                    'ADX': s.get('adx', ''),
                    'ROC_12m_%': s.get('roc_252', ''),
                    'ROC_6m_%': s.get('roc_126', ''),
                    'ROC_3m_%': s.get('roc_63', ''),
                    'ROC_1m_%': s.get('roc_21', ''),
                    'SMA50': s.get('sma50', ''),
                    'SMA200': s.get('sma200', ''),
                    'Dist_Max_52w_%': s.get('dist_max_52w', ''),
                    'Vol_Avg_20d': s.get('vol_avg', ''),
                    'Stop_Loss': s.get('stop_loss', ''),
                    'Target': s.get('target', ''),
                    'Riesgo_$': s.get('riesgo_usd', ''),
                    'Beneficio_$': s.get('beneficio_usd', ''),
                    'R:R': s.get('ratio_rr', '1:2'),
                })

        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        log.info(f"CSV exportado: {filepath}")
        return filepath
    except Exception as e:
        log.error(f"Error exportando CSV: {e}")
        return None


def export_all_csv(all_signals: dict, csv_dir=None):
    """
    Exporta TODAS las senales a un CSV combinado.
    """
    if not all_signals:
        return None
    csv_dir = csv_dir or _SCRIPT_DIR
    os.makedirs(csv_dir, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"v2free_resumen_{ts}.csv"
    filepath = os.path.join(csv_dir, filename)

    columns = [
        'Estrategia', 'Empresa', 'Ticker', 'Sector', 'Precio', 'Score',
        'Pullback_%', 'RSI_14', 'Stop_Loss', 'Target', 'R:R'
    ]
    try:
        rows = []
        for strat_name, signals in all_signals.items():
            for s in signals:
                rows.append({
                    'Estrategia': strat_name,
                    'Empresa': s.get('name', s['ticker']),
                    'Ticker': s['ticker'],
                    'Sector': s['sector'],
                    'Precio': s.get('price', ''),
                    'Score': s['score'],
                    'Pullback_%': f"{s['pullback_actual']}%",
                    'RSI_14': s.get('rsi', ''),
                    'Stop_Loss': s.get('stop_loss', ''),
                    'Target': s.get('target', ''),
                    'R:R': s.get('ratio_rr', '1:2'),
                })
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        log.info(f"CSV resumen exportado: {filepath}")
        return filepath
    except Exception as e:
        log.error(f"Error exportando CSV resumen: {e}")
        return None


# ============================================================================
# SCHEDULER ENGINE
# ============================================================================

class ScanScheduler:
    """Motor de ejecucion periodica de tareas v2Free."""

    def __init__(self, scan_fn=None, notify_fn=None, on_update=None):
        self.tasks: list[ScheduledTask] = []
        self.scan_fn = scan_fn
        self.notify_fn = notify_fn
        self.on_update = on_update
        self._thread = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._state_file = os.path.join(_SCRIPT_DIR, 'scheduler_state.json')

    def add_task(self, task: ScheduledTask):
        with self._lock:
            self.tasks.append(task)
        log.info(f"Tarea agregada: {task}")
        self.save_state()

    def remove_task(self, index: int):
        with self._lock:
            if 0 <= index < len(self.tasks):
                removed = self.tasks.pop(index)
                log.info(f"Tarea eliminada: {removed}")
        self.save_state()

    def get_tasks(self):
        with self._lock:
            return list(self.tasks)

    def clear_tasks(self):
        with self._lock:
            self.tasks.clear()
        self.save_state()

    def save_state(self):
        try:
            with self._lock:
                data = [t.to_dict() for t in self.tasks]
            with open(self._state_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            log.error(f"Error guardando estado: {e}")

    def load_state(self):
        if not os.path.isfile(self._state_file):
            return
        try:
            with open(self._state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            with self._lock:
                self.tasks = [ScheduledTask.from_dict(d) for d in data]
            log.info(f"Restauradas {len(self.tasks)} tareas")
        except Exception as e:
            log.error(f"Error cargando estado: {e}")

    def _execute_task(self, task: ScheduledTask):
        log.info(f"Ejecutando: {task.strategy_name}")
        try:
            signals = []
            if self.scan_fn:
                signals = self.scan_fn(task.strategy_name, None)
            task.last_results = signals
            task.last_run = datetime.now()
            task.run_count += 1

            # Telegram
            if task.telegram_alert and self.notify_fn and signals:
                try:
                    self.notify_fn(task.strategy_name, signals)
                except Exception as e:
                    log.error(f"Error Telegram: {e}")

            # CSV
            if task.export_csv and signals:
                export_signals_csv(task.strategy_name, signals, task.csv_dir)

            # Callback UI
            if self.on_update:
                try:
                    self.on_update(task, signals)
                except Exception as e:
                    log.error(f"Error callback: {e}")

            self.save_state()
            log.info(f"Completado: {task.strategy_name} -> {len(signals)} senales")

        except Exception as e:
            log.error(f"Error ejecutando {task.strategy_name}: {e}")
            import traceback
            traceback.print_exc()

    def start(self):
        if self._thread and self._thread.is_alive():
            log.warning("Scheduler ya esta corriendo")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="v2free_scheduler")
        self._thread.start()
        log.info("Scheduler v2Free iniciado")

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        log.info("Scheduler v2Free detenido")

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _loop(self):
        log.info("Scheduler loop v2Free iniciado")
        while not self._stop_event.is_set():
            with self._lock:
                due_tasks = [t for t in self.tasks if t.is_due()]

            for task in due_tasks:
                if self._stop_event.is_set():
                    break
                self._execute_task(task)

            self._stop_event.wait(30)

    def run_now(self, task_or_index):
        if isinstance(task_or_index, int):
            with self._lock:
                if 0 <= task_or_index < len(self.tasks):
                    task = self.tasks[task_or_index]
                else:
                    return
        else:
            task = task_or_index

        threading.Thread(
            target=self._execute_task, args=(task,),
            daemon=True, name=f"run_{task.strategy_name}"
        ).start()

    def run_strategy_now(self, strategy_name):
        temp_task = ScheduledTask(strategy_name, 'Diario', telegram_alert=False, export_csv=False)
        threading.Thread(
            target=self._execute_task, args=(temp_task,),
            daemon=True, name=f"run_{strategy_name}"
        ).start()
        return temp_task
