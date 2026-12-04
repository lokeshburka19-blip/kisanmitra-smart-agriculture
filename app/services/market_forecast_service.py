import pandas as pd
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from app.core.config import get_settings
from app.schemas.crop import MarketForecastInput, MarketForecastResponse, MarketForecastResult, ModelEvaluation
from app.services.market_service import market_price_service
import logging
import warnings

warnings.filterwarnings('ignore')

try:
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.stattools import adfuller
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False

try:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, mean_squared_error
    from sklearn.model_selection import TimeSeriesSplit
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

logger = logging.getLogger(__name__)


class MarketForecastService:
    def __init__(self):
        self.settings = get_settings()
        self.min_data_points = 30

    def forecast(self, inp: MarketForecastInput) -> MarketForecastResponse:
        # Use up to 5 years of data for better model training
        history = market_price_service.get_price_history(
            inp.crop, inp.state, inp.district, inp.market, days=1825
        )

        if len(history) < self.min_data_points:
            return MarketForecastResponse(
                crop=inp.crop,
                state=inp.state,
                district=inp.district,
                market=inp.market,
                forecast_days=inp.forecast_days,
                historical_data_points=len(history),
                evaluation=ModelEvaluation(
                    mae=0, rmse=0, mape=0, model_used="insufficient_data"
                ),
                forecast=[],
                data_sufficient=False,
                warning=f"Insufficient historical data ({len(history)} points). Minimum {self.min_data_points} required for reliable forecasting."
            )

        df = self._prepare_dataframe(history)
        prices = df['modal_price'].values
        dates = df['date'].values

        model_name = inp.model.lower()
        if model_name == "auto":
            model_name = self._select_best_model(prices)

        if model_name == "arima" and STATSMODELS_AVAILABLE:
            forecast_result, evaluation = self._arima_forecast(prices, inp.forecast_days)
        elif model_name == "rf" and SKLEARN_AVAILABLE:
            forecast_result, evaluation = self._rf_forecast(prices, inp.forecast_days)
        elif model_name == "lr" and SKLEARN_AVAILABLE:
            forecast_result, evaluation = self._lr_forecast(prices, inp.forecast_days)
        else:
            forecast_result, evaluation = self._naive_forecast(prices, inp.forecast_days)
            model_name = "naive"

        last_date = df['date'].iloc[-1]
        forecast_dates = [last_date + timedelta(days=i+1) for i in range(inp.forecast_days)]

        forecast = []
        for i, (date, pred, lower, upper) in enumerate(zip(forecast_dates, forecast_result['predictions'],
                                                            forecast_result['lower_bounds'],
                                                            forecast_result['upper_bounds'])):
            forecast.append(MarketForecastResult(
                date=date.strftime('%Y-%m-%d'),
                predicted_price=round(pred, 2),
                lower_bound=round(lower, 2),
                upper_bound=round(upper, 2)
            ))

        return MarketForecastResponse(
            crop=inp.crop,
            state=inp.state,
            district=inp.district,
            market=inp.market,
            forecast_days=inp.forecast_days,
            historical_data_points=len(history),
            evaluation=evaluation,
            forecast=forecast,
            data_sufficient=True,
            warning=None
        )

    def _prepare_dataframe(self, history: List) -> pd.DataFrame:
        records = []
        for h in history:
            records.append({
                'date': pd.to_datetime(h.date),
                'modal_price': h.modal_price
            })
        df = pd.DataFrame(records)
        df = df.sort_values('date').reset_index(drop=True)
        df = df.set_index('date').resample('D').ffill().reset_index()
        return df

    def _select_best_model(self, prices: np.ndarray) -> str:
        if len(prices) < 50:
            return "lr"
        # Try ARIMA if statsmodels available
        if STATSMODELS_AVAILABLE:
            try:
                result = adfuller(prices)
                if result[1] < 0.05:
                    return "arima"
            except Exception:
                pass
        # Fallback to RandomForest if sklearn available
        if SKLEARN_AVAILABLE:
            return "rf"
        # Last resort: Linear Regression
        return "lr"

    def _arima_forecast(self, prices: np.ndarray, horizon: int) -> Tuple[Dict, ModelEvaluation]:
        try:
            best_aic = np.inf
            best_order = (1, 1, 1)
            for p in range(0, 3):
                for d in range(0, 2):
                    for q in range(0, 3):
                        if p == 0 and d == 0 and q == 0:
                            continue
                        try:
                            model = ARIMA(prices, order=(p, d, q))
                            fitted = model.fit()
                            if fitted.aic < best_aic:
                                best_aic = fitted.aic
                                best_order = (p, d, q)
                        except:
                            continue

            model = ARIMA(prices, order=best_order)
            fitted = model.fit()

            forecast_result = fitted.get_forecast(steps=horizon)
            predictions = forecast_result.predicted_mean
            conf_int = forecast_result.conf_int(alpha=0.05)

            train_size = int(len(prices) * 0.8)
            train, test = prices[:train_size], prices[train_size:]
            if len(test) > 0:
                test_model = ARIMA(train, order=best_order)
                test_fitted = test_model.fit()
                test_pred = test_fitted.forecast(steps=len(test))
                mae = mean_absolute_error(test, test_pred)
                rmse = np.sqrt(mean_squared_error(test, test_pred))
                mape = np.mean(np.abs((test - test_pred) / test)) * 100
            else:
                mae = rmse = mape = 0

            return {
                'predictions': predictions,
                'lower_bounds': conf_int[:, 0],
                'upper_bounds': conf_int[:, 1]
            }, ModelEvaluation(
                mae=round(mae, 2),
                rmse=round(rmse, 2),
                mape=round(mape, 2),
                model_used=f"ARIMA{best_order}"
            )
        except Exception as e:
            logger.error(f"ARIMA forecast failed: {e}")
            return self._naive_forecast(prices, horizon)

    def _rf_forecast(self, prices: np.ndarray, horizon: int) -> Tuple[Dict, ModelEvaluation]:
        try:
            window_size = min(30, len(prices) // 3)
            X, y = self._create_features(prices, window_size)

            train_size = int(len(X) * 0.8)
            X_train, X_test = X[:train_size], X[train_size:]
            y_train, y_test = y[:train_size], y[train_size:]

            model = RandomForestRegressor(n_estimators=100, random_state=42, max_depth=10)
            model.fit(X_train, y_train)

            test_pred = model.predict(X_test) if len(X_test) > 0 else np.array([])
            mae = mean_absolute_error(y_test, test_pred) if len(test_pred) > 0 else 0
            rmse = np.sqrt(mean_squared_error(y_test, test_pred)) if len(test_pred) > 0 else 0
            mape = np.mean(np.abs((y_test - test_pred) / y_test)) * 100 if len(test_pred) > 0 else 0

            last_window = prices[-window_size:].reshape(1, -1)
            predictions = []
            lower_bounds = []
            upper_bounds = []

            current_window = last_window.copy()
            for _ in range(horizon):
                pred = model.predict(current_window)[0]
                predictions.append(pred)

                if len(test_pred) > 0:
                    std = np.std(y_test - test_pred)
                    lower_bounds.append(pred - 1.96 * std)
                    upper_bounds.append(pred + 1.96 * std)
                else:
                    std = np.std(prices) * 0.05
                    lower_bounds.append(pred - 1.96 * std)
                    upper_bounds.append(pred + 1.96 * std)

                current_window = np.roll(current_window, -1)
                current_window[0, -1] = pred

            return {
                'predictions': np.array(predictions),
                'lower_bounds': np.array(lower_bounds),
                'upper_bounds': np.array(upper_bounds)
            }, ModelEvaluation(
                mae=round(mae, 2),
                rmse=round(rmse, 2),
                mape=round(mape, 2),
                model_used="RandomForest"
            )
        except Exception as e:
            logger.error(f"RF forecast failed: {e}")
            return self._naive_forecast(prices, horizon)

    def _lr_forecast(self, prices: np.ndarray, horizon: int) -> Tuple[Dict, ModelEvaluation]:
        try:
            window_size = min(30, len(prices) // 3)
            X, y = self._create_features(prices, window_size)

            train_size = int(len(X) * 0.8)
            X_train, X_test = X[:train_size], X[train_size:]
            y_train, y_test = y[:train_size], y[train_size:]

            model = LinearRegression()
            model.fit(X_train, y_train)

            test_pred = model.predict(X_test) if len(X_test) > 0 else np.array([])
            mae = mean_absolute_error(y_test, test_pred) if len(test_pred) > 0 else 0
            rmse = np.sqrt(mean_squared_error(y_test, test_pred)) if len(test_pred) > 0 else 0
            mape = np.mean(np.abs((y_test - test_pred) / y_test)) * 100 if len(test_pred) > 0 else 0

            last_window = prices[-window_size:].reshape(1, -1)
            predictions = []
            lower_bounds = []
            upper_bounds = []

            current_window = last_window.copy()
            for _ in range(horizon):
                pred = model.predict(current_window)[0]
                predictions.append(pred)

                if len(test_pred) > 0:
                    std = np.std(y_test - test_pred)
                    lower_bounds.append(pred - 1.96 * std)
                    upper_bounds.append(pred + 1.96 * std)
                else:
                    std = np.std(prices) * 0.05
                    lower_bounds.append(pred - 1.96 * std)
                    upper_bounds.append(pred + 1.96 * std)

                current_window = np.roll(current_window, -1)
                current_window[0, -1] = pred

            return {
                'predictions': np.array(predictions),
                'lower_bounds': np.array(lower_bounds),
                'upper_bounds': np.array(upper_bounds)
            }, ModelEvaluation(
                mae=round(mae, 2),
                rmse=round(rmse, 2),
                mape=round(mape, 2),
                model_used="LinearRegression"
            )
        except Exception as e:
            logger.error(f"LR forecast failed: {e}")
            return self._naive_forecast(prices, horizon)

    def _naive_forecast(self, prices: np.ndarray, horizon: int) -> Tuple[Dict, ModelEvaluation]:
        last_price = prices[-1]
        trend = np.mean(np.diff(prices[-30:])) if len(prices) >= 30 else 0
        std = np.std(prices[-30:]) if len(prices) >= 30 else np.std(prices) * 0.05

        predictions = []
        lower_bounds = []
        upper_bounds = []

        for i in range(horizon):
            pred = last_price + trend * (i + 1)
            predictions.append(pred)
            lower_bounds.append(pred - 1.96 * std)
            upper_bounds.append(pred + 1.96 * std)

        train_size = int(len(prices) * 0.8)
        test = prices[train_size:]
        if len(test) > 1:
            naive_pred = np.roll(test, 1)
            naive_pred[0] = prices[train_size - 1]
            mae = mean_absolute_error(test, naive_pred)
            rmse = np.sqrt(mean_squared_error(test, naive_pred))
            mape = np.mean(np.abs((test - naive_pred) / test)) * 100
        else:
            mae = rmse = mape = 0

        return {
            'predictions': np.array(predictions),
            'lower_bounds': np.array(lower_bounds),
            'upper_bounds': np.array(upper_bounds)
        }, ModelEvaluation(
            mae=round(mae, 2),
            rmse=round(rmse, 2),
            mape=round(mape, 2),
            model_used="Naive"
        )

    def _create_features(self, prices: np.ndarray, window_size: int) -> Tuple[np.ndarray, np.ndarray]:
        X, y = [], []
        for i in range(window_size, len(prices)):
            X.append(prices[i-window_size:i])
            y.append(prices[i])
        return np.array(X), np.array(y)


market_forecast_service = MarketForecastService()