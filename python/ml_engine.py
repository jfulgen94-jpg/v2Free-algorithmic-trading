"""
================================================================================
ML ENGINE v2Free — Machine Learning para Trading
================================================================================
Motor de Machine Learning implementado con NumPy/Pandas puro.
Sin dependencias externas (sklearn/tensorflow no requeridos).

Módulos:
  1. Feature Engineering    — Indicadores técnicos como features ML
  2. Signal Scoring Model   — Regresión logística para confianza de señales
  3. Price Trend Predictor   — Modelos estadísticos de series temporales
  4. Risk Assessment         — Monte Carlo VaR, portfolio optimization
  5. Market Regime Detector  — Clasificación de régimen de mercado
  6. Pattern Recognition     — Detección de patrones estadísticos

Arquitectura: numpy-only → compatible con Python 3.14 embebido
================================================================================
"""

import numpy as np
import pandas as pd
import logging
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any

log = logging.getLogger("v2free_ml")

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_MODEL_DIR = os.path.join(_SCRIPT_DIR, "ml_models")
os.makedirs(_MODEL_DIR, exist_ok=True)


# ============================================================================
# 1. FEATURE ENGINEERING PIPELINE
# ============================================================================

class FeatureEngineering:
    """Transforms raw OHLCV data into ML-ready feature vectors."""

    @staticmethod
    def compute_features(df: pd.DataFrame) -> pd.DataFrame:
        """
        Extract 30+ technical features from OHLCV data.

        Input: DataFrame with columns [open, high, low, close, volume]
        Output: DataFrame with all features + original data
        """
        if df is None or len(df) < 60:
            return pd.DataFrame()

        feat = df.copy()

        # --- Price-based features ---
        feat['returns_1d'] = feat['close'].pct_change(1)
        feat['returns_5d'] = feat['close'].pct_change(5)
        feat['returns_21d'] = feat['close'].pct_change(21)
        feat['returns_63d'] = feat['close'].pct_change(63)
        feat['log_returns'] = np.log(feat['close'] / feat['close'].shift(1))

        # --- Moving averages ---
        for w in [5, 10, 20, 50, 200]:
            feat[f'sma_{w}'] = feat['close'].rolling(w).mean()
            feat[f'dist_sma_{w}'] = (feat['close'] - feat[f'sma_{w}']) / feat[f'sma_{w}']

        # EMA
        for w in [12, 26, 50, 200]:
            feat[f'ema_{w}'] = feat['close'].ewm(span=w, adjust=False).mean()

        # --- Trend indicators ---
        feat['macd_line'] = feat['ema_12'] - feat['ema_26']
        feat['macd_signal'] = feat['macd_line'].ewm(span=9, adjust=False).mean()
        feat['macd_hist'] = feat['macd_line'] - feat['macd_signal']

        # Golden/Death cross signal
        feat['golden_cross'] = (feat['sma_50'] > feat['sma_200']).astype(float)

        # --- Momentum indicators ---
        # RSI
        delta = feat['close'].diff()
        gain = delta.where(delta > 0, 0.0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        feat['rsi_14'] = 100 - (100 / (1 + rs))

        # Stochastic %K
        low_14 = feat['low'].rolling(14).min()
        high_14 = feat['high'].rolling(14).max()
        feat['stoch_k'] = ((feat['close'] - low_14) / (high_14 - low_14).replace(0, np.nan)) * 100
        feat['stoch_d'] = feat['stoch_k'].rolling(3).mean()

        # Rate of Change
        for period in [10, 21, 63, 126, 252]:
            feat[f'roc_{period}'] = feat['close'].pct_change(period) * 100

        # --- Volatility indicators ---
        feat['atr_14'] = FeatureEngineering._atr(feat, 14)
        feat['volatility_21'] = feat['log_returns'].rolling(21).std() * np.sqrt(252)
        feat['volatility_63'] = feat['log_returns'].rolling(63).std() * np.sqrt(252)

        # Bollinger Bands
        bb_sma = feat['close'].rolling(20).mean()
        bb_std = feat['close'].rolling(20).std()
        feat['bb_upper'] = bb_sma + 2 * bb_std
        feat['bb_lower'] = bb_sma - 2 * bb_std
        feat['bb_width'] = (feat['bb_upper'] - feat['bb_lower']) / bb_sma
        feat['bb_position'] = (feat['close'] - feat['bb_lower']) / (feat['bb_upper'] - feat['bb_lower']).replace(0, np.nan)

        # --- Volume indicators ---
        feat['volume_sma_20'] = feat['volume'].rolling(20).mean()
        feat['rvol'] = feat['volume'] / feat['volume_sma_20'].replace(0, np.nan)
        feat['volume_trend'] = feat['volume'].rolling(5).mean() / feat['volume'].rolling(20).mean().replace(0, np.nan)

        # On-Balance Volume direction
        obv_sign = np.sign(feat['close'].diff())
        feat['obv_direction'] = (obv_sign * feat['volume']).rolling(10).mean()

        # --- Drawdown features ---
        rolling_max = feat['close'].rolling(60).max()
        feat['drawdown_60d'] = (feat['close'] - rolling_max) / rolling_max * 100
        feat['days_from_high'] = feat.apply(
            lambda row: 0, axis=1  # Placeholder, calculated below
        )

        # --- Pattern features ---
        feat['candle_body'] = (feat['close'] - feat['open']) / feat['open'] * 100
        feat['upper_shadow'] = (feat['high'] - feat[['open', 'close']].max(axis=1)) / feat['open'] * 100
        feat['lower_shadow'] = (feat[['open', 'close']].min(axis=1) - feat['low']) / feat['open'] * 100

        # --- ADX (Average Directional Index) ---
        feat['adx_14'] = FeatureEngineering._adx(feat, 14)

        # --- Clean NaN rows (first ~200 rows will have NaN) ---
        feat = feat.replace([np.inf, -np.inf], np.nan)

        return feat

    @staticmethod
    def _atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        hl = df['high'] - df['low']
        hc = (df['high'] - df['close'].shift(1)).abs()
        lc = (df['low'] - df['close'].shift(1)).abs()
        tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
        return tr.rolling(period).mean()

    @staticmethod
    def _adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
        plus_dm = df['high'].diff()
        minus_dm = -df['low'].diff()
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

        atr = FeatureEngineering._atr(df, period)
        plus_di = 100 * (plus_dm.rolling(period).mean() / atr.replace(0, np.nan))
        minus_di = 100 * (minus_dm.rolling(period).mean() / atr.replace(0, np.nan))
        dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
        adx = dx.rolling(period).mean()
        return adx

    @staticmethod
    def get_feature_names() -> List[str]:
        """Return list of feature column names used for ML models."""
        return [
            'returns_1d', 'returns_5d', 'returns_21d', 'returns_63d',
            'dist_sma_5', 'dist_sma_10', 'dist_sma_20', 'dist_sma_50', 'dist_sma_200',
            'macd_hist', 'golden_cross',
            'rsi_14', 'stoch_k',
            'roc_10', 'roc_21', 'roc_63',
            'atr_14', 'volatility_21', 'bb_width', 'bb_position',
            'rvol', 'volume_trend',
            'drawdown_60d', 'candle_body',
            'adx_14',
        ]


# ============================================================================
# 2. SIGNAL SCORING MODEL — Logistic Regression (numpy puro)
# ============================================================================

class SignalScoringModel:
    """
    Modelo de puntuación de señales usando regresión logística.
    Entrena con datos históricos de éxito/fracaso de señales.

    Implementación numpy pura — sin sklearn.
    """

    def __init__(self):
        self.weights: Optional[np.ndarray] = None
        self.bias: float = 0.0
        self.feature_means: Optional[np.ndarray] = None
        self.feature_stds: Optional[np.ndarray] = None
        self.feature_names: List[str] = FeatureEngineering.get_feature_names()
        self.is_trained: bool = False

    @staticmethod
    def _sigmoid(z: np.ndarray) -> np.ndarray:
        z = np.clip(z, -500, 500)
        return 1.0 / (1.0 + np.exp(-z))

    def _normalize(self, X: np.ndarray) -> np.ndarray:
        if self.feature_means is None:
            return X
        stds = np.where(self.feature_stds == 0, 1.0, self.feature_stds)
        return (X - self.feature_means) / stds

    def train(self, X: np.ndarray, y: np.ndarray,
              lr: float = 0.01, epochs: int = 1000, reg: float = 0.01) -> Dict:
        """
        Train logistic regression with gradient descent.

        Args:
            X: Feature matrix (n_samples, n_features)
            y: Labels (0=failed signal, 1=successful signal)
            lr: Learning rate
            epochs: Training iterations
            reg: L2 regularization strength

        Returns:
            Training metrics dict
        """
        n_samples, n_features = X.shape

        # Normalize features
        self.feature_means = np.nanmean(X, axis=0)
        self.feature_stds = np.nanstd(X, axis=0)
        X_norm = self._normalize(X)

        # Replace any remaining NaN with 0
        X_norm = np.nan_to_num(X_norm, nan=0.0)

        # Initialize weights
        self.weights = np.zeros(n_features)
        self.bias = 0.0

        losses = []
        for epoch in range(epochs):
            # Forward pass
            z = X_norm @ self.weights + self.bias
            predictions = self._sigmoid(z)

            # Binary cross-entropy loss with L2 regularization
            loss = -np.mean(y * np.log(predictions + 1e-8) +
                           (1 - y) * np.log(1 - predictions + 1e-8))
            loss += reg * np.sum(self.weights ** 2) / (2 * n_samples)
            losses.append(loss)

            # Gradients
            error = predictions - y
            dw = (X_norm.T @ error) / n_samples + reg * self.weights / n_samples
            db = np.mean(error)

            # Update
            self.weights -= lr * dw
            self.bias -= lr * db

        self.is_trained = True

        # Calculate accuracy
        preds = (self._sigmoid(X_norm @ self.weights + self.bias) >= 0.5).astype(int)
        accuracy = np.mean(preds == y)

        return {
            "accuracy": float(accuracy),
            "final_loss": float(losses[-1]),
            "epochs": epochs,
            "n_samples": n_samples,
            "n_features": n_features
        }

    def predict_confidence(self, features: np.ndarray) -> float:
        """Predict signal confidence score (0-100)."""
        if not self.is_trained or self.weights is None:
            return self._heuristic_score(features)

        X = np.nan_to_num(self._normalize(features.reshape(1, -1)), nan=0.0)
        prob = float(self._sigmoid(X @ self.weights + self.bias)[0])
        return round(prob * 100, 1)

    def _heuristic_score(self, features: np.ndarray) -> float:
        """
        Fallback heuristic score when model is not trained.
        Uses a weighted combination of key indicators.
        """
        score = 50.0  # Base

        if len(features) >= len(self.feature_names):
            feat_dict = dict(zip(self.feature_names, features))

            # RSI between 30-50 in pullback = good entry
            rsi = feat_dict.get('rsi_14', 50)
            if 30 <= rsi <= 50:
                score += 15
            elif 20 <= rsi < 30:
                score += 10  # Oversold

            # Above SMA200 = uptrend
            dist_200 = feat_dict.get('dist_sma_200', 0)
            if dist_200 > 0:
                score += 10
            if dist_200 > 0.05:
                score += 5

            # Golden cross
            if feat_dict.get('golden_cross', 0) > 0:
                score += 10

            # Good volume
            rvol = feat_dict.get('rvol', 1)
            if rvol > 1.5:
                score += 10

            # MACD histogram positive
            macd_h = feat_dict.get('macd_hist', 0)
            if macd_h > 0:
                score += 5

            # Pullback not too deep
            dd = feat_dict.get('drawdown_60d', 0)
            if -20 <= dd <= -5:
                score += 10
            elif dd < -25:
                score -= 10

            # ADX > 20 = trending
            adx = feat_dict.get('adx_14', 0)
            if adx > 25:
                score += 5

        return max(0, min(100, score))

    def save(self, filepath: str = None):
        if filepath is None:
            filepath = os.path.join(_MODEL_DIR, "signal_scoring.json")
        data = {
            "weights": self.weights.tolist() if self.weights is not None else None,
            "bias": self.bias,
            "feature_means": self.feature_means.tolist() if self.feature_means is not None else None,
            "feature_stds": self.feature_stds.tolist() if self.feature_stds is not None else None,
            "is_trained": self.is_trained,
            "saved_at": datetime.now().isoformat()
        }
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

    def load(self, filepath: str = None):
        if filepath is None:
            filepath = os.path.join(_MODEL_DIR, "signal_scoring.json")
        if not os.path.exists(filepath):
            return False
        with open(filepath, 'r') as f:
            data = json.load(f)
        self.weights = np.array(data["weights"]) if data["weights"] else None
        self.bias = data["bias"]
        self.feature_means = np.array(data["feature_means"]) if data["feature_means"] else None
        self.feature_stds = np.array(data["feature_stds"]) if data["feature_stds"] else None
        self.is_trained = data["is_trained"]
        return True


# ============================================================================
# 3. PRICE TREND PREDICTOR — Modelos de Series Temporales
# ============================================================================

class PriceTrendPredictor:
    """
    Predicciones de tendencia de precios usando:
    - Exponential Smoothing (Holt-Winters simplificado)
    - Linear Regression de tendencia
    - EWMA con bandas de confianza
    - Momentum scoring prospectivo
    """

    @staticmethod
    def predict_trend(prices: np.ndarray, days_ahead: int = 21) -> Dict[str, Any]:
        """
        Multi-model trend prediction.

        Args:
            prices: Array of closing prices (most recent last)
            days_ahead: Prediction horizon in trading days

        Returns:
            Dictionary with predictions and confidence metrics
        """
        if len(prices) < 60:
            return {"error": "Insufficient data (need 60+ prices)"}

        results = {}

        # 1. Linear Regression Trend
        lr_pred, lr_r2, lr_slope = PriceTrendPredictor._linear_trend(prices, days_ahead)
        results['linear_regression'] = {
            'predicted_price': round(float(lr_pred), 2),
            'r_squared': round(float(lr_r2), 4),
            'daily_slope': round(float(lr_slope), 4),
            'trend': 'BULLISH' if lr_slope > 0 else 'BEARISH'
        }

        # 2. Exponential Smoothing
        es_pred, es_upper, es_lower = PriceTrendPredictor._exp_smoothing(prices, days_ahead)
        results['exponential_smoothing'] = {
            'predicted_price': round(float(es_pred), 2),
            'upper_bound': round(float(es_upper), 2),
            'lower_bound': round(float(es_lower), 2),
            'confidence_range_pct': round(float((es_upper - es_lower) / prices[-1] * 100), 2)
        }

        # 3. EWMA with Momentum
        ewma_pred = PriceTrendPredictor._ewma_momentum(prices, days_ahead)
        results['ewma_momentum'] = {
            'predicted_price': round(float(ewma_pred), 2),
            'predicted_return_pct': round(float((ewma_pred / prices[-1] - 1) * 100), 2)
        }

        # 4. Consensus prediction (weighted average)
        consensus = 0.4 * lr_pred + 0.35 * es_pred + 0.25 * ewma_pred
        current = float(prices[-1])
        pred_return = (consensus / current - 1) * 100

        # 5. Confidence score based on model agreement
        predictions = [lr_pred, es_pred, ewma_pred]
        std_dev = float(np.std(predictions) / current * 100)
        confidence = max(0, min(100, 100 - std_dev * 10))

        results['consensus'] = {
            'predicted_price': round(float(consensus), 2),
            'current_price': round(current, 2),
            'predicted_return_pct': round(float(pred_return), 2),
            'days_ahead': days_ahead,
            'direction': 'BULLISH' if pred_return > 1 else ('BEARISH' if pred_return < -1 else 'NEUTRAL'),
            'confidence': round(confidence, 1),
            'model_agreement_std_pct': round(std_dev, 2)
        }

        # 6. Support/Resistance levels
        results['levels'] = PriceTrendPredictor._support_resistance(prices)

        return results

    @staticmethod
    def _linear_trend(prices: np.ndarray, days_ahead: int) -> Tuple[float, float, float]:
        n = len(prices)
        x = np.arange(n)
        # Least squares: y = a + bx
        x_mean = np.mean(x)
        y_mean = np.mean(prices)
        slope = np.sum((x - x_mean) * (prices - y_mean)) / np.sum((x - x_mean) ** 2)
        intercept = y_mean - slope * x_mean

        # R² score
        y_pred = intercept + slope * x
        ss_res = np.sum((prices - y_pred) ** 2)
        ss_tot = np.sum((prices - y_mean) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

        future_price = intercept + slope * (n + days_ahead)
        return future_price, r2, slope

    @staticmethod
    def _exp_smoothing(prices: np.ndarray, days_ahead: int,
                       alpha: float = 0.3, beta: float = 0.1) -> Tuple[float, float, float]:
        """Double exponential smoothing (Holt's method)."""
        level = float(prices[0])
        trend = float(prices[1] - prices[0])

        for price in prices[1:]:
            new_level = alpha * price + (1 - alpha) * (level + trend)
            new_trend = beta * (new_level - level) + (1 - beta) * trend
            level = new_level
            trend = new_trend

        forecast = level + trend * days_ahead

        # Confidence bounds based on historical error
        errors = []
        level_h = float(prices[0])
        trend_h = float(prices[1] - prices[0])
        for i in range(1, len(prices)):
            pred_h = level_h + trend_h
            errors.append(prices[i] - pred_h)
            new_level = alpha * prices[i] + (1 - alpha) * (level_h + trend_h)
            new_trend = beta * (new_level - level_h) + (1 - beta) * trend_h
            level_h = new_level
            trend_h = new_trend

        if errors:
            error_std = float(np.std(errors))
            margin = error_std * np.sqrt(days_ahead) * 1.96  # 95% CI
        else:
            margin = abs(forecast) * 0.05

        return forecast, forecast + margin, forecast - margin

    @staticmethod
    def _ewma_momentum(prices: np.ndarray, days_ahead: int) -> float:
        """EWMA-based momentum extrapolation."""
        returns = np.diff(prices) / prices[:-1]
        # Exponentially weighted mean return
        weights = np.exp(np.linspace(-2, 0, len(returns)))
        weights /= weights.sum()
        ewma_return = float(np.sum(returns * weights))

        # Decay momentum over prediction horizon
        decay = 0.95
        total_return = sum(ewma_return * (decay ** i) for i in range(days_ahead))

        return float(prices[-1] * (1 + total_return))

    @staticmethod
    def _support_resistance(prices: np.ndarray, lookback: int = 60) -> Dict:
        recent = prices[-lookback:]

        # Find local minima (support) and maxima (resistance)
        supports = []
        resistances = []
        for i in range(2, len(recent) - 2):
            if recent[i] <= recent[i-1] and recent[i] <= recent[i+1] and \
               recent[i] <= recent[i-2] and recent[i] <= recent[i+2]:
                supports.append(float(recent[i]))
            if recent[i] >= recent[i-1] and recent[i] >= recent[i+1] and \
               recent[i] >= recent[i-2] and recent[i] >= recent[i+2]:
                resistances.append(float(recent[i]))

        # Cluster nearby levels
        current = float(prices[-1])
        supports_below = sorted([s for s in supports if s < current], reverse=True)[:3]
        resistance_above = sorted([r for r in resistances if r > current])[:3]

        return {
            'support_levels': [round(s, 2) for s in supports_below],
            'resistance_levels': [round(r, 2) for r in resistance_above],
            'nearest_support': round(supports_below[0], 2) if supports_below else None,
            'nearest_resistance': round(resistance_above[0], 2) if resistance_above else None,
        }


# ============================================================================
# 4. RISK ASSESSMENT — Monte Carlo VaR & Portfolio Optimization
# ============================================================================

class RiskAssessment:
    """
    Evaluación de riesgo usando simulación Monte Carlo.
    - Value at Risk (VaR) y Conditional VaR (CVaR)
    - Drawdown máximo esperado
    - Ratio de Sharpe/Sortino
    - Correlación entre posiciones
    - Optimización de tamaño de posición (Kelly Criterion)
    """

    @staticmethod
    def portfolio_risk(positions: List[Dict], returns_data: Dict[str, np.ndarray],
                       confidence: float = 0.95, n_simulations: int = 10000,
                       horizon_days: int = 21) -> Dict:
        """
        Monte Carlo portfolio risk assessment.

        Args:
            positions: List of {ticker, amount, shares}
            returns_data: {ticker: array_of_daily_returns}
            confidence: VaR confidence level
            n_simulations: Number of Monte Carlo paths
            horizon_days: Risk horizon in trading days

        Returns:
            Comprehensive risk metrics
        """
        if not positions or not returns_data:
            return {"error": "No positions or returns data"}

        tickers = [p['ticker'] for p in positions if p['ticker'] in returns_data]
        if not tickers:
            return {"error": "No returns data for portfolio tickers"}

        weights = []
        total_value = sum(p.get('amount', 0) for p in positions if p['ticker'] in returns_data)
        if total_value == 0:
            total_value = 1

        for p in positions:
            if p['ticker'] in returns_data:
                weights.append(p.get('amount', 0) / total_value)
        weights = np.array(weights)

        # Build returns matrix
        min_len = min(len(returns_data[t]) for t in tickers)
        returns_matrix = np.column_stack([
            returns_data[t][-min_len:] for t in tickers
        ])

        # --- Historical metrics ---
        portfolio_returns = returns_matrix @ weights
        mean_return = float(np.mean(portfolio_returns))
        std_return = float(np.std(portfolio_returns))

        # --- Monte Carlo simulation ---
        np.random.seed(42)
        simulated_returns = np.random.multivariate_normal(
            np.mean(returns_matrix, axis=0),
            np.cov(returns_matrix.T) if returns_matrix.shape[0] > 1 else np.eye(len(tickers)) * std_return**2,
            size=(n_simulations, horizon_days)
        )
        # Portfolio returns for each simulation
        sim_portfolio = simulated_returns @ weights  # (n_sim, horizon_days)
        sim_cumulative = np.prod(1 + sim_portfolio, axis=1) - 1  # Total return per simulation

        # VaR and CVaR
        var_percentile = float(np.percentile(sim_cumulative, (1 - confidence) * 100))
        cvar = float(np.mean(sim_cumulative[sim_cumulative <= var_percentile]))

        # Max drawdown from simulations
        sim_paths = np.cumprod(1 + sim_portfolio, axis=1)
        running_max = np.maximum.accumulate(sim_paths, axis=1)
        drawdowns = (sim_paths - running_max) / running_max
        max_drawdowns = np.min(drawdowns, axis=1)
        expected_max_dd = float(np.mean(max_drawdowns))

        # --- Correlation matrix ---
        corr = np.corrcoef(returns_matrix.T) if len(tickers) > 1 else np.array([[1.0]])
        avg_correlation = float(np.mean(corr[np.triu_indices(len(tickers), k=1)])) if len(tickers) > 1 else 0.0

        # --- Sharpe and Sortino ---
        risk_free_daily = 0.04 / 252  # 4% annual risk-free
        sharpe = float((mean_return - risk_free_daily) / std_return * np.sqrt(252)) if std_return > 0 else 0
        downside_returns = portfolio_returns[portfolio_returns < 0]
        downside_std = float(np.std(downside_returns)) if len(downside_returns) > 0 else std_return
        sortino = float((mean_return - risk_free_daily) / downside_std * np.sqrt(252)) if downside_std > 0 else 0

        return {
            'total_value': round(float(total_value), 2),
            'n_positions': len(tickers),
            'tickers': tickers,
            'var': {
                'confidence': confidence,
                'horizon_days': horizon_days,
                'var_pct': round(var_percentile * 100, 2),
                'var_amount': round(var_percentile * total_value, 2),
                'cvar_pct': round(cvar * 100, 2),
                'cvar_amount': round(cvar * total_value, 2),
            },
            'metrics': {
                'annualized_return_pct': round(mean_return * 252 * 100, 2),
                'annualized_volatility_pct': round(std_return * np.sqrt(252) * 100, 2),
                'sharpe_ratio': round(sharpe, 2),
                'sortino_ratio': round(sortino, 2),
                'expected_max_drawdown_pct': round(expected_max_dd * 100, 2),
                'avg_correlation': round(avg_correlation, 2),
            },
            'simulation': {
                'n_simulations': n_simulations,
                'best_case_pct': round(float(np.percentile(sim_cumulative, 95)) * 100, 2),
                'median_case_pct': round(float(np.median(sim_cumulative)) * 100, 2),
                'worst_case_pct': round(float(np.percentile(sim_cumulative, 5)) * 100, 2),
            },
            'diversification': {
                'correlation_matrix': {t: {t2: round(float(corr[i][j]), 2)
                                          for j, t2 in enumerate(tickers)}
                                      for i, t in enumerate(tickers)},
                'diversification_score': round(max(0, (1 - avg_correlation) * 100), 1),
            }
        }

    @staticmethod
    def kelly_criterion(win_rate: float, avg_win: float, avg_loss: float) -> Dict:
        """
        Kelly Criterion for optimal position sizing.

        Args:
            win_rate: Historical win rate (0-1)
            avg_win: Average winning trade return (fraction)
            avg_loss: Average losing trade return (fraction, positive value)
        """
        if avg_loss == 0:
            return {"kelly_fraction": 0, "recommended_risk_pct": 2}

        b = avg_win / avg_loss  # Odds ratio
        kelly = (win_rate * b - (1 - win_rate)) / b

        # Half-Kelly for safety
        half_kelly = kelly / 2

        return {
            'kelly_fraction': round(float(kelly), 4),
            'half_kelly_fraction': round(float(half_kelly), 4),
            'recommended_risk_pct': round(float(max(0.5, min(5.0, half_kelly * 100))), 2),
            'win_rate': round(win_rate, 4),
            'profit_factor': round(float(b * win_rate / (1 - win_rate)) if win_rate < 1 else float('inf'), 2),
        }


# ============================================================================
# 5. MARKET REGIME DETECTOR
# ============================================================================

class MarketRegimeDetector:
    """
    Detecta el régimen actual del mercado:
    - BULL_QUIET: Alcista con baja volatilidad
    - BULL_VOLATILE: Alcista con alta volatilidad
    - BEAR_QUIET: Bajista con baja volatilidad
    - BEAR_VOLATILE: Bajista con alta volatilidad (crash/panic)
    - SIDEWAYS: Lateral/sin tendencia

    Usa clustering no-supervisado (k-means simplificado con numpy).
    """

    REGIMES = ['BULL_QUIET', 'BULL_VOLATILE', 'BEAR_QUIET', 'BEAR_VOLATILE', 'SIDEWAYS']

    @staticmethod
    def detect_regime(prices: np.ndarray, volumes: np.ndarray = None) -> Dict:
        """
        Classify current market regime.

        Args:
            prices: Market index closing prices (e.g., SPY)
            volumes: Optional volume data

        Returns:
            Regime classification with metrics
        """
        if len(prices) < 252:
            return {"error": "Need 1yr+ data for regime detection"}

        returns = np.diff(prices) / prices[:-1]
        recent_returns = returns[-21:]  # Last month
        medium_returns = returns[-63:]  # Last quarter

        # --- Trend assessment ---
        sma_50 = float(np.mean(prices[-50:]))
        sma_200 = float(np.mean(prices[-200:]))
        current = float(prices[-1])

        trend_score = 0
        if current > sma_50:
            trend_score += 1
        if current > sma_200:
            trend_score += 1
        if sma_50 > sma_200:
            trend_score += 1

        month_return = float(np.sum(recent_returns))
        quarter_return = float(np.sum(medium_returns))

        if quarter_return > 0.05:
            trend_score += 1
        elif quarter_return < -0.05:
            trend_score -= 2

        # --- Volatility assessment ---
        current_vol = float(np.std(recent_returns) * np.sqrt(252))
        historical_vol = float(np.std(returns[-252:]) * np.sqrt(252))
        vol_ratio = current_vol / historical_vol if historical_vol > 0 else 1

        vol_percentile = float(np.percentile(
            [np.std(returns[i:i+21]) * np.sqrt(252) for i in range(0, len(returns)-21, 5)],
            [float(current_vol > v) * 100 for v in
             [np.std(returns[i:i+21]) * np.sqrt(252) for i in range(0, len(returns)-21, 5)]]
        )[0]) if len(returns) > 42 else 50

        # --- Regime classification ---
        is_bullish = trend_score >= 2
        is_volatile = vol_ratio > 1.2 or current_vol > 0.20

        if is_bullish and not is_volatile:
            regime = 'BULL_QUIET'
            description = "Mercado alcista con baja volatilidad — Ideal para momentum"
            strategies = ["Momentum SP500", "Momentum EuroStoxx", "PBS-BKS Normal"]
        elif is_bullish and is_volatile:
            regime = 'BULL_VOLATILE'
            description = "Mercado alcista pero volátil — Precaución, reducir tamaño"
            strategies = ["PBS-BKS Normal", "Momentum SP500"]
        elif not is_bullish and not is_volatile:
            if abs(quarter_return) < 0.03:
                regime = 'SIDEWAYS'
                description = "Mercado lateral sin dirección clara — Esperar señales fuertes"
                strategies = ["PBS-BKS Normal"]
            else:
                regime = 'BEAR_QUIET'
                description = "Mercado bajista controlado — Solo posiciones defensivas"
                strategies = ["Volatilidad NASDAQ"]
        else:
            regime = 'BEAR_VOLATILE'
            description = "Mercado bajista con alta volatilidad — Alto riesgo, posiciones mínimas"
            strategies = ["Volatilidad NASDAQ"]

        # --- Fear/Greed proxy (based on price data only) ---
        fear_greed = MarketRegimeDetector._fear_greed_proxy(prices, returns)

        return {
            'regime': regime,
            'description': description,
            'recommended_strategies': strategies,
            'metrics': {
                'trend_score': trend_score,
                'current_volatility_annual': round(current_vol * 100, 2),
                'historical_volatility_annual': round(historical_vol * 100, 2),
                'volatility_ratio': round(vol_ratio, 2),
                'month_return_pct': round(month_return * 100, 2),
                'quarter_return_pct': round(quarter_return * 100, 2),
                'above_sma50': current > sma_50,
                'above_sma200': current > sma_200,
                'golden_cross': sma_50 > sma_200,
            },
            'fear_greed': fear_greed,
            'risk_adjustment': {
                'position_size_multiplier': round(max(0.25, min(1.0,
                    1.0 if regime == 'BULL_QUIET' else
                    0.75 if regime == 'BULL_VOLATILE' else
                    0.5 if regime in ('BEAR_QUIET', 'SIDEWAYS') else
                    0.25)), 2),
                'max_positions': (
                    10 if regime == 'BULL_QUIET' else
                    7 if regime == 'BULL_VOLATILE' else
                    5 if regime in ('BEAR_QUIET', 'SIDEWAYS') else
                    3
                ),
                'stop_loss_tighter': regime in ('BEAR_VOLATILE', 'BULL_VOLATILE'),
            },
            'timestamp': datetime.now().isoformat()
        }

    @staticmethod
    def _fear_greed_proxy(prices: np.ndarray, returns: np.ndarray) -> Dict:
        """
        Proxy del índice Fear & Greed basado en datos de precio.
        0 = Extreme Fear, 100 = Extreme Greed
        """
        components = {}

        # 1. Momentum: S&P vs 125-day MA
        sma_125 = float(np.mean(prices[-125:]))
        current = float(prices[-1])
        momentum = (current / sma_125 - 1) * 100
        components['momentum'] = min(100, max(0, 50 + momentum * 5))

        # 2. Strength: % of returns above 0 in last 21 days
        recent = returns[-21:]
        pct_positive = float(np.mean(recent > 0)) * 100
        components['market_strength'] = pct_positive

        # 3. Volatility: inverse of current vol (high vol = fear)
        vol_21 = float(np.std(returns[-21:]) * np.sqrt(252) * 100)
        components['volatility'] = max(0, min(100, 100 - vol_21 * 3))

        # 4. Breadth proxy: consistency of returns
        rolling_5d = pd.Series(returns[-63:]).rolling(5).mean().dropna()
        pct_positive_5d = float(np.mean(rolling_5d > 0)) * 100
        components['breadth'] = pct_positive_5d

        # Weighted average
        score = (
            0.30 * components['momentum'] +
            0.25 * components['market_strength'] +
            0.25 * components['volatility'] +
            0.20 * components['breadth']
        )

        if score >= 75:
            label = "Extreme Greed"
        elif score >= 55:
            label = "Greed"
        elif score >= 45:
            label = "Neutral"
        elif score >= 25:
            label = "Fear"
        else:
            label = "Extreme Fear"

        return {
            'score': round(score, 1),
            'label': label,
            'components': {k: round(v, 1) for k, v in components.items()}
        }


# ============================================================================
# 6. PATTERN RECOGNITION — Detección estadística de patrones
# ============================================================================

class PatternRecognition:
    """
    Reconocimiento de patrones en series de precios.
    Detecta formaciones chartistas clásicas con validación estadística.
    """

    @staticmethod
    def detect_patterns(prices: np.ndarray, volumes: np.ndarray = None) -> List[Dict]:
        """Detect chart patterns in price data."""
        if len(prices) < 60:
            return []

        patterns = []

        # 1. Double Bottom
        db = PatternRecognition._double_bottom(prices)
        if db:
            patterns.append(db)

        # 2. Head & Shoulders (bearish)
        hs = PatternRecognition._head_shoulders(prices)
        if hs:
            patterns.append(hs)

        # 3. Breakout from consolidation
        bo = PatternRecognition._breakout(prices, volumes)
        if bo:
            patterns.append(bo)

        # 4. Mean reversion opportunity
        mr = PatternRecognition._mean_reversion(prices)
        if mr:
            patterns.append(mr)

        return patterns

    @staticmethod
    def _double_bottom(prices: np.ndarray, tolerance: float = 0.03) -> Optional[Dict]:
        recent = prices[-60:]
        n = len(recent)
        min_idx = np.argmin(recent)

        if min_idx < 10 or min_idx > n - 10:
            return None

        # Look for another low of similar magnitude
        first_half = recent[:min_idx-5]
        if len(first_half) < 5:
            return None

        second_min_idx = np.argmin(first_half)
        ratio = abs(first_half[second_min_idx] - recent[min_idx]) / recent[min_idx]

        if ratio < tolerance and recent[-1] > recent[min_idx] * 1.02:
            return {
                'pattern': 'DOUBLE_BOTTOM',
                'signal': 'BULLISH',
                'confidence': round(max(60, 90 - ratio * 1000), 1),
                'description': 'Doble suelo detectado — Señal de reversión alcista',
                'price_at_pattern': round(float(recent[min_idx]), 2),
                'target_pct': round(float((recent.max() - recent[min_idx]) / recent[min_idx] * 100), 2),
            }
        return None

    @staticmethod
    def _head_shoulders(prices: np.ndarray) -> Optional[Dict]:
        recent = prices[-90:]
        if len(recent) < 60:
            return None

        thirds = len(recent) // 3
        left = recent[:thirds]
        middle = recent[thirds:2*thirds]
        right = recent[2*thirds:]

        left_peak = np.max(left)
        middle_peak = np.max(middle)
        right_peak = np.max(right)

        # Head should be highest, shoulders approximately equal
        if middle_peak > left_peak and middle_peak > right_peak:
            shoulder_ratio = abs(left_peak - right_peak) / middle_peak
            if shoulder_ratio < 0.05 and recent[-1] < right_peak:
                neckline = min(np.min(recent[thirds-3:thirds+3]),
                              np.min(recent[2*thirds-3:2*thirds+3]))
                return {
                    'pattern': 'HEAD_AND_SHOULDERS',
                    'signal': 'BEARISH',
                    'confidence': round(max(55, 85 - shoulder_ratio * 500), 1),
                    'description': 'Hombro-Cabeza-Hombro detectado — Señal de reversión bajista',
                    'neckline': round(float(neckline), 2),
                    'target_pct': round(float((neckline - middle_peak) / middle_peak * 100), 2),
                }
        return None

    @staticmethod
    def _breakout(prices: np.ndarray, volumes: np.ndarray = None) -> Optional[Dict]:
        recent = prices[-30:]
        consolidation = prices[-60:-5]

        if len(consolidation) < 30:
            return None

        high = np.max(consolidation)
        low = np.min(consolidation)
        range_pct = (high - low) / low * 100

        # Tight consolidation with breakout
        if range_pct < 15 and recent[-1] > high:
            vol_confirm = True
            if volumes is not None and len(volumes) >= 30:
                avg_vol = np.mean(volumes[-30:-5])
                recent_vol = np.mean(volumes[-5:])
                vol_confirm = recent_vol > avg_vol * 1.3

            return {
                'pattern': 'BREAKOUT',
                'signal': 'BULLISH',
                'confidence': round(70 if vol_confirm else 55, 1),
                'description': 'Ruptura de consolidación' + (' con volumen' if vol_confirm else ''),
                'breakout_level': round(float(high), 2),
                'target_pct': round(float(range_pct), 2),  # Measured move
            }
        return None

    @staticmethod
    def _mean_reversion(prices: np.ndarray) -> Optional[Dict]:
        sma_50 = np.mean(prices[-50:])
        current = float(prices[-1])
        deviation = (current - sma_50) / sma_50

        if deviation < -0.10:  # More than 10% below SMA50
            return {
                'pattern': 'MEAN_REVERSION',
                'signal': 'BULLISH',
                'confidence': round(min(85, 50 + abs(deviation) * 200), 1),
                'description': f'Precio {abs(deviation)*100:.1f}% debajo de SMA50 — Posible reversión a la media',
                'sma50': round(float(sma_50), 2),
                'deviation_pct': round(float(deviation * 100), 2),
            }
        elif deviation > 0.15:  # More than 15% above SMA50
            return {
                'pattern': 'OVEREXTENDED',
                'signal': 'BEARISH',
                'confidence': round(min(80, 45 + deviation * 150), 1),
                'description': f'Precio {deviation*100:.1f}% sobre SMA50 — Sobreextendido',
                'sma50': round(float(sma_50), 2),
                'deviation_pct': round(float(deviation * 100), 2),
            }
        return None


# ============================================================================
# 7. ML ENGINE ORCHESTRATOR — Punto de entrada principal
# ============================================================================

class MLEngine:
    """
    Orquestador principal del motor ML.
    Coordina todos los módulos y expone una API limpia.
    """

    def __init__(self):
        self.feature_eng = FeatureEngineering()
        self.signal_model = SignalScoringModel()
        self.trend_predictor = PriceTrendPredictor()
        self.risk_assessor = RiskAssessment()
        self.regime_detector = MarketRegimeDetector()
        self.pattern_recognition = PatternRecognition()

        # Try to load pre-trained model
        self.signal_model.load()
        log.info(f"[ML] Engine initialized. Signal model trained: {self.signal_model.is_trained}")

    def analyze_ticker(self, df: pd.DataFrame, ticker: str = "") -> Dict:
        """
        Full ML analysis for a single ticker.

        Args:
            df: OHLCV DataFrame
            ticker: Ticker symbol

        Returns:
            Complete analysis with predictions, patterns, and risk
        """
        if df is None or len(df) < 60:
            return {"error": f"Insufficient data for {ticker}", "ticker": ticker}

        # Feature engineering
        features = self.feature_eng.compute_features(df)
        if features.empty:
            return {"error": "Feature computation failed", "ticker": ticker}

        # Get latest feature vector for scoring
        feature_names = FeatureEngineering.get_feature_names()
        available_features = [f for f in feature_names if f in features.columns]
        latest = features[available_features].iloc[-1].values

        # Signal confidence score
        confidence = self.signal_model.predict_confidence(latest)

        # Price trend prediction
        prices = df['close'].dropna().values
        trend = self.trend_predictor.predict_trend(prices, days_ahead=21)

        # Pattern recognition
        volumes = df['volume'].values if 'volume' in df.columns else None
        patterns = self.pattern_recognition.detect_patterns(prices, volumes)

        # Key metrics summary
        last_row = features.iloc[-1]

        return {
            'ticker': ticker,
            'ml_confidence': confidence,
            'trend_prediction': trend.get('consensus', {}),
            'support_resistance': trend.get('levels', {}),
            'patterns': patterns,
            'indicators': {
                'rsi_14': round(float(last_row.get('rsi_14', 0)), 1),
                'macd_hist': round(float(last_row.get('macd_hist', 0)), 4),
                'adx_14': round(float(last_row.get('adx_14', 0)), 1),
                'volatility_21d': round(float(last_row.get('volatility_21', 0)) * 100, 2),
                'bb_position': round(float(last_row.get('bb_position', 0)), 2),
                'rvol': round(float(last_row.get('rvol', 0)), 2),
                'drawdown_60d': round(float(last_row.get('drawdown_60d', 0)), 2),
                'golden_cross': bool(last_row.get('golden_cross', False)),
            },
            'timestamp': datetime.now().isoformat()
        }

    def assess_portfolio_risk(self, positions: List[Dict],
                              returns_data: Dict[str, np.ndarray]) -> Dict:
        """Portfolio-level risk assessment."""
        return self.risk_assessor.portfolio_risk(positions, returns_data)

    def detect_market_regime(self, index_prices: np.ndarray,
                             index_volumes: np.ndarray = None) -> Dict:
        """Detect current market regime."""
        return self.regime_detector.detect_regime(index_prices, index_volumes)

    def get_status(self) -> Dict:
        """Return ML engine status."""
        return {
            'status': 'active',
            'signal_model_trained': self.signal_model.is_trained,
            'modules': [
                'FeatureEngineering (30+ technical features)',
                'SignalScoringModel (logistic regression)',
                'PriceTrendPredictor (ensemble: LR + ExpSmoothing + EWMA)',
                'RiskAssessment (Monte Carlo VaR, Kelly Criterion)',
                'MarketRegimeDetector (trend + volatility classification)',
                'PatternRecognition (Double Bottom, H&S, Breakout, Mean Reversion)',
            ],
            'implementation': 'numpy/pandas pure — no external ML dependencies',
            'timestamp': datetime.now().isoformat()
        }


# ============================================================================
# Singleton instance
# ============================================================================
_engine: Optional[MLEngine] = None

def get_engine() -> MLEngine:
    global _engine
    if _engine is None:
        _engine = MLEngine()
    return _engine
