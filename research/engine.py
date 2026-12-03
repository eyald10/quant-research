"""
Generic research engine: data loading, weight-based backtests, benchmark
comparison, in-sample / out-of-sample split and parameter sweeps.

Any strategy = a function that takes a price Series (or DataFrame) and returns
target weights (0..1, NaN = no decision yet) aligned to the same index.
"""
import itertools
import os
from pathlib import Path

import numpy as np
import pandas as pd
import vectorbt as vbt

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Rough costs for a liquid ETF; change per experiment if needed
DEFAULT_FEES = 0.0005      # 5 bps per trade
DEFAULT_SLIPPAGE = 0.0005  # 5 bps per trade
DEFAULT_CASH = 100_000


# ---------------------------------------------------------------- data
def load_prices(tickers, start="2005-01-01", end=None, refresh=False) -> pd.DataFrame:
    """Daily adjusted closes from Yahoo Finance, cached as CSV in data/."""
    import yfinance as yf

    if isinstance(tickers, str):
        tickers = [tickers]
    DATA_DIR.mkdir(exist_ok=True)
    frames = {}
    for t in tickers:
        path = DATA_DIR / f"{t}.csv"
        if path.exists() and not refresh:
            s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
        else:
            df = yf.download(t, start="1990-01-01", auto_adjust=True, progress=False)
            if df.empty:
                raise RuntimeError(f"No data for {t} (Yahoo may be rate-limiting, try again)")
            s = df["Close"].squeeze()
            s.to_csv(path)
        s.name = t
        frames[t] = s
    out = pd.concat(frames, axis=1).loc[start:end]
    return out


# ---------------------------------------------------------------- backtest
def apply_threshold(weights: pd.Series, threshold=0.0) -> pd.Series:
    """Only rebalance when the target moves more than `threshold` from the last
    traded target (avoids many tiny trades). Returns NaN where no order is sent."""
    if threshold <= 0:
        return weights
    out = pd.Series(np.nan, index=weights.index)
    last = None
    for ts, w in weights.items():
        if pd.isna(w):
            continue
        if last is None or abs(w - last) > threshold or (w == 0 and last != 0):
            out[ts] = w
            last = w
    return out


def run_backtest(close, weights, fees=DEFAULT_FEES, slippage=DEFAULT_SLIPPAGE,
                 init_cash=DEFAULT_CASH, threshold=0.0):
    """Hold `weights` (fraction of equity) at each close.
    The test starts automatically on the first bar that has a weight (after warm-up)."""
    weights = weights.loc[weights.first_valid_index():]
    close = close.loc[weights.index]
    if isinstance(weights, pd.Series):
        weights = apply_threshold(weights, threshold)
    return vbt.Portfolio.from_orders(
        close, size=weights, size_type="targetpercent",
        fees=fees, slippage=slippage, init_cash=init_cash, freq="1D",
    )


def buy_and_hold(close, init_cash=DEFAULT_CASH, fees=DEFAULT_FEES):
    return vbt.Portfolio.from_holding(close, init_cash=init_cash, fees=fees, freq="1D")


# ---------------------------------------------------------------- metrics
def metrics(pf) -> dict:
    value = pf.value()
    rets = value.pct_change().dropna()
    years = (value.index[-1] - value.index[0]).days / 365.25
    total = value.iloc[-1] / value.iloc[0] - 1
    cagr = (1 + total) ** (1 / years) - 1 if years > 0 else np.nan
    vol = rets.std() * np.sqrt(252)
    sharpe = rets.mean() / rets.std() * np.sqrt(252) if rets.std() > 0 else np.nan
    dd = (value / value.cummax() - 1).min()
    try:
        exposure = float((pf.asset_value() / value).mean())
        n_trades = int(pf.orders.count())
    except Exception:
        exposure, n_trades = np.nan, np.nan
    return {
        "Total return %": round(total * 100, 1),
        "CAGR %": round(cagr * 100, 2),
        "Volatility %": round(vol * 100, 1),
        "Sharpe": round(sharpe, 2),
        "Max drawdown %": round(dd * 100, 1),
        "Calmar": round(cagr / abs(dd), 2) if dd < 0 else np.nan,
        "Avg exposure %": round(exposure * 100, 0),
        "Orders": n_trades,
    }


def compare(close, weights, label="Strategy", **bt_kwargs) -> pd.DataFrame:
    """Strategy vs Buy & Hold of the same asset, side by side."""
    pf = run_backtest(close, weights, **bt_kwargs)
    first = weights.first_valid_index()
    bh = buy_and_hold(close.loc[first:])
    return pd.DataFrame({label: metrics(pf), "Buy & Hold": metrics(bh)}), pf, bh


def split_compare(close, weight_fn, oos_start, **params) -> pd.DataFrame:
    """Same strategy, measured separately on in-sample and out-of-sample periods.
    Weights are computed on the full history (so indicators are warm), then each
    period is backtested on its own."""
    w = weight_fn(close, **params)
    rows = {}
    for name, sl in [("In-sample", slice(None, oos_start)), ("Out-of-sample", slice(oos_start, None))]:
        c, ww = close.loc[sl], w.loc[sl]
        rows[f"{name} strategy"] = metrics(run_backtest(c, ww))
        rows[f"{name} B&H"] = metrics(buy_and_hold(c.loc[ww.first_valid_index():]))
    return pd.DataFrame(rows)


def param_sweep(close, weight_fn, grid: dict, metric="Sharpe", **bt_kwargs) -> pd.DataFrame:
    """Run weight_fn over every combination in `grid` and return one row per combo."""
    keys = list(grid)
    rows = []
    for combo in itertools.product(*grid.values()):
        params = dict(zip(keys, combo))
        m = metrics(run_backtest(close, weight_fn(close, **params), **bt_kwargs))
        rows.append({**params, **m})
    return pd.DataFrame(rows).sort_values(metric, ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- experiment log
def log_experiment(name, params: dict, result: dict, notes="", path=None):
    """Append one line per experiment so you keep a record of EVERYTHING you tried
    (important for judging overfitting later)."""
    path = Path(path or Path(__file__).resolve().parent.parent / "experiments.csv")
    row = {"timestamp": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), "name": name,
           "params": str(params), **result, "notes": notes}
    df = pd.DataFrame([row])
    df.to_csv(path, mode="a", header=not path.exists(), index=False)
    return path
