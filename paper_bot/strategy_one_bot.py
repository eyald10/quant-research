"""
Strategy #1 shadow track on Alpaca PAPER trading (virtual money only).

Run ~30 minutes before the US close (GitHub Actions does this automatically).
  1. Checks the market is open and we are inside the decision window.
  2. Downloads daily closes up to YESTERDAY (same data the backtest uses).
  3. Computes today's target weight with the SAME function as the research notebook.
  4. Sends a market-on-close order for the difference (skips tiny changes).
  5. Appends one line to logs/strategy_one_log.csv.

Required environment variables (GitHub secrets):
  APCA_API_KEY_ID, APCA_API_SECRET_KEY   - PAPER keys from app.alpaca.markets

Usage:
  python paper_bot/strategy_one_bot.py            # normal run (respects time window)
  python paper_bot/strategy_one_bot.py --force    # ignore the time window
  python paper_bot/strategy_one_bot.py --dry-run  # compute and log, do not send orders
"""
import argparse
import csv
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from strategies.strategy_one_xlk import DEFAULT_PARAMS, latest_target  # noqa: E402

SYMBOL = "XLK"
PARAMS = DEFAULT_PARAMS            # keep identical to the backtest
REBALANCE_THRESHOLD = 0.05         # skip if target differs from current weight by <5% of equity
WINDOW_MIN, WINDOW_MAX = 12, 50    # minutes before close in which the bot acts
LOG_PATH = ROOT / "logs" / "strategy_one_log.csv"


def get_clients():
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.trading.client import TradingClient

    key, secret = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        sys.exit("Missing APCA_API_KEY_ID / APCA_API_SECRET_KEY")
    # paper=True is hard-coded: this bot can never touch a live account
    return TradingClient(key, secret, paper=True), StockHistoricalDataClient(key, secret)


def daily_closes(data_client, today) -> pd.Series:
    """Split/dividend-adjusted daily closes, strictly before `today`."""
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame

    req = StockBarsRequest(
        symbol_or_symbols=SYMBOL, timeframe=TimeFrame.Day,
        start=datetime.now(timezone.utc) - timedelta(days=550),
        adjustment=Adjustment.ALL, feed=DataFeed.IEX,
    )
    df = data_client.get_stock_bars(req).df
    if isinstance(df.index, pd.MultiIndex):
        df = df.xs(SYMBOL, level=0)
    close = df["close"]
    close.index = pd.to_datetime(close.index).tz_convert("America/New_York").date
    close = close[close.index < today]
    return close.astype(float)


def plan_order(target_w, equity, price, current_qty, threshold=REBALANCE_THRESHOLD):
    """Pure function (easy to test): returns (side, qty) or (None, 0)."""
    target_qty = math.floor(target_w * equity / price) if target_w > 0 else 0
    diff = target_qty - current_qty
    current_w = current_qty * price / equity if equity else 0.0
    exiting = target_w == 0 and current_qty > 0
    if diff == 0 or (abs(target_w - current_w) < threshold and not exiting):
        return None, 0
    return ("buy" if diff > 0 else "sell"), abs(diff)


def write_log(row: dict):
    LOG_PATH.parent.mkdir(exist_ok=True)
    new = not LOG_PATH.exists()
    with open(LOG_PATH, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
    from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest

    trading, data = get_clients()
    clock = trading.get_clock()
    mins_to_close = (clock.next_close - clock.timestamp).total_seconds() / 60
    if not args.force:
        if not clock.is_open:
            print("Market closed - nothing to do."); return
        if not (WINDOW_MIN <= mins_to_close <= WINDOW_MAX):
            print(f"{mins_to_close:.0f} min to close - outside window, skipping."); return

    today = pd.Timestamp(clock.timestamp).tz_convert("America/New_York").date()

    # Don't send twice on the same day
    open_orders = trading.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, symbols=[SYMBOL]))
    if open_orders and not args.dry_run:
        print("An open order already exists for today - skipping."); return

    close = daily_closes(data, today)
    target_w = latest_target(close, **PARAMS)
    price = float(close.iloc[-1])
    acct = trading.get_account()
    equity = float(acct.equity)
    try:
        qty_now = int(float(trading.get_open_position(SYMBOL).qty))
    except Exception:
        qty_now = 0

    side, qty = plan_order(target_w, equity, price, qty_now)
    sma = float(close.iloc[-PARAMS["sma_len"]:].mean())
    action = "none"
    if side and not args.dry_run:
        trading.submit_order(MarketOrderRequest(
            symbol=SYMBOL, qty=qty,
            side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
            time_in_force=TimeInForce.CLS,   # market-on-close, like the backtest
        ))
        action = f"{side} {qty}"
    elif side:
        action = f"(dry) {side} {qty}"

    row = {
        "date": str(today), "last_close": round(price, 2), "sma": round(sma, 2),
        "above_sma": bool(price > sma), "target_weight": round(target_w, 4),
        "qty_before": qty_now, "action": action, "equity": round(equity, 2),
    }
    write_log(row)
    print(row)


if __name__ == "__main__":
    main()
