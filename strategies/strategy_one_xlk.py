"""
Strategy #1 - XLK trend filter + volatility targeting.

Same logic as the QuantConnect version (StrategyOne_XLK_Shadow):
  * Hold XLK only while the last close is above its 250-day SMA.
  * Position size = target_vol / annualized 21-day volatility, capped at max_weight.
  * Decision is made ~30 min before the close using data up to YESTERDAY's close
    (that is what QuantConnect does with daily bars), and executed at TODAY's close.

The same functions are used by the research notebook (backtest) and by the
Alpaca paper bot (live shadow track), so research and live never drift apart.
"""
import numpy as np
import pandas as pd

DEFAULT_PARAMS = dict(sma_len=250, vol_len=21, target_vol=0.25, max_weight=1.0)


def raw_weights(close: pd.Series, sma_len=250, vol_len=21, target_vol=0.25, max_weight=1.0) -> pd.Series:
    """Target weight computed from closes up to and including each bar (no shift)."""
    sma = close.rolling(sma_len).mean()
    # QuantConnect uses 21 daily closes -> 20 returns, sample std (ddof=1)
    vol = close.pct_change().rolling(vol_len - 1).std() * np.sqrt(252)
    w = (target_vol / vol).clip(upper=max_weight)
    in_trend = close > sma
    w = w.where(in_trend & (vol > 0), 0.0)
    w[sma.isna() | vol.isna()] = np.nan  # not warmed up yet
    return w


def target_weights(close: pd.Series, **params) -> pd.Series:
    """Weights to hold at each bar's close, decided with the previous bar's data.
    This is the function the backtest uses."""
    p = {**DEFAULT_PARAMS, **params}
    return raw_weights(close, **p).shift(1)


def latest_target(close: pd.Series, **params) -> float:
    """Target weight for TODAY's close, given closes up to yesterday.
    This is the function the live paper bot uses."""
    p = {**DEFAULT_PARAMS, **params}
    w = raw_weights(close, **p).iloc[-1]
    return 0.0 if pd.isna(w) else float(w)
