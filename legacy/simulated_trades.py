import warnings
import numpy as np
import pandas as pd
import yfinance as yf


def get_stock_data(symbol, period="1y"):
    df = yf.download(symbol, period=period, interval="1d", auto_adjust=True, progress=False)
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError(f"No price data returned for '{symbol}'")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.droplevel(1)

    dates = df.index
    high, low, close = df["High"].values, df["Low"].values, df["Close"].values
    return df


def _simulate(direction, high, low, close, dates, i, horizon, risk_pct, rr):
    """Walk forward from entry day i. Returns trade dict or None if neither level is hit."""
    entry_price = close[i]
    risk = entry_price * risk_pct
    if direction == "Long":
        stop, target = entry_price - risk, entry_price + risk * rr
    else:
        stop, target = entry_price + risk, entry_price - risk * rr

    for j in range(i + 1, min(i + horizon, len(close) - 1) + 1):
        if direction == "Long":
            hit_stop, hit_target = low[j] <= stop, high[j] >= target
        else:
            hit_stop, hit_target = high[j] >= stop, low[j] <= target

        # If both levels are touched on the same day, assume the stop hit first (conservative)
        if hit_stop:
            return dict(Direction=direction, Entry_Date=dates[i], Entry_Price=entry_price,
                        Stop_Loss=stop, Target=target, Exit_Date=dates[j],
                        Exit_Price=stop, Outcome="Loss", Holding_Days=j - i)
        if hit_target:
            return dict(Direction=direction, Entry_Date=dates[i], Entry_Price=entry_price,
                        Stop_Loss=stop, Target=target, Exit_Date=dates[j],
                        Exit_Price=target, Outcome="Win", Holding_Days=j - i)
    return None  # neither stop nor target hit within the horizon


def generate_trades(stock_name, time_horizon, risk_reward_ratio, success_rate,
                    risk_pct=None, n_trades=10, seed=None):
    """
    Build n_trades long and n_trades short trades from the last 1 year of Yahoo Finance
    daily prices, matching the requested time horizon, risk-reward ratio and success rate.

    Parameters
    ----------
    stock_name : str      Yahoo ticker, e.g. "AAPL" or "RY.TO"
    time_horizon : int    Max holding period in trading days. A trade must hit its
                          target or stop within this window.
    risk_reward_ratio : float   Reward / Risk (e.g. 2 -> target is 2x the stop distance)
    success_rate : float  Share of winning trades per side, 0-1 (e.g. 0.6 -> 6 of 10 win)
    risk_pct : float, optional  Stop distance as a fraction of entry price. Defaults to
                          1 std-dev of the stock's move over the time horizon.
    n_trades : int        Trades per direction (default 10)
    seed : int, optional  For reproducible sampling

    Returns
    -------
    pandas.DataFrame with one row per trade.
    """
    if not 0 <= success_rate <= 1:
        raise ValueError("success_rate must be between 0 and 1")

    # 1. Download 1 year of daily prices
    df = pd.read_csv(f"{stock_name}.csv", index_col=0, parse_dates=True)
    if df.empty:
        raise ValueError(f"No price data returned for '{stock_name}'")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.droplevel(1)

    dates = df.index
    high, low, close = df["High"].values, df["Low"].values, df["Close"].values

    if risk_pct is None:
        daily_vol = pd.Series(close).pct_change().std()
        risk_pct = daily_vol * np.sqrt(time_horizon)

    rng = np.random.default_rng(seed)
    n_wins = int(round(success_rate * n_trades))
    n_losses = n_trades - n_wins

    # 2. For each direction, simulate a trade from every possible entry day,
    #    then sample the required number of winners and losers.
    trades = []
    for direction in ("Long", "Short"):
        wins, losses = [], []
        for i in range(len(close) - 1):
            t = _simulate(direction, high, low, close, dates, i, time_horizon,
                          risk_pct, risk_reward_ratio)
            if t:
                (wins if t["Outcome"] == "Win" else losses).append(t)

        if len(wins) < n_wins or len(losses) < n_losses:
            warnings.warn(
                f"{direction}: only {len(wins)} winning / {len(losses)} losing setups available "
                f"(needed {n_wins}/{n_losses}). Success rate may differ from requested. "
                f"Try a longer horizon or a lower risk-reward ratio."
            )
        pick = lambda pool, k: [pool[x] for x in rng.choice(len(pool), min(k, len(pool)), replace=False)]
        trades += pick(wins, n_wins) + pick(losses, n_losses)

    # 3. Build output dataframe
    out = pd.DataFrame(trades)
    sign = np.where(out["Direction"] == "Long", 1, -1)
    out["Return_%"] = ((out["Exit_Price"] - out["Entry_Price"]) / out["Entry_Price"] * sign * 100).round(2)
    out["R_Multiple"] = np.where(out["Outcome"] == "Win", risk_reward_ratio, -1.0)
    out.insert(0, "Stock", stock_name)
    out = out.sort_values(["Direction", "Entry_Date"]).reset_index(drop=True)
    out.insert(0, "Trade_ID", range(1, len(out) + 1))
    for c in ("Entry_Price", "Stop_Loss", "Target", "Exit_Price"):
        out[c] = out[c].round(2)
    return out

#region get stocks data
symbols = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "HINDUNILVR.NS", "ICICIBANK.NS",
    "INFY.NS", "KOTAKBANK.NS", "ITC.NS", "HDFC.NS", "LT.NS", "BAJFINANCE.NS",
    "ASIANPAINT.NS", "AXISBANK.NS", "TITAN.NS", "MARUTI.NS", "SBIN.NS",
    "HCLTECH.NS", "TECHM.NS", "ONGC.NS", "NESTLEIND.NS", "BAJAJFINSV.NS",
    "NTPC.NS", "POWERGRID.NS", "SUNPHARMA.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS",
    "DRREDDY.NS", "ULTRACEMCO.NS", "M&M.NS", "COALINDIA.NS", "BRITANNIA.NS",
    "JSWSTEEL.NS", "GRASIM.NS", "SHREECEM.NS", "ADANIPORTS.NS", "DIVISLAB.NS",
    "CIPLA.NS", "EICHERMOT.NS", "TATAMOTORS.NS", "ONGC.NS", "IOC.NS",
    "HINDALCO.NS", "TATASTEEL.NS", "UPL.NS", "INDUSINDBK.NS", "VEDL.NS",
    "WIPRO.NS", "SBILIFE.NS", "BAJAJ-AUTO.NS", "DRREDDY.NS", "BPCL.NS",
    "HEROMOTOCO.NS", "JSWSTEEL.NS", "SHREECEM.NS","^NSE","^NSEBANK"
]

#Executing starting with Downloading the data for each symbol and saving it to a CSV file

for sym in symbols:
    try:
        df = get_stock_data(sym, period="2y")
        print(f"Downloaded {len(df)} rows for {sym}")
        df.to_csv(f"{sym}.csv", index=True)
    except Exception as e:
        print(f"Error downloading data for {sym}: {e}")


#endregion


# if __name__ == "__main__":
#     symbol = "AAPL"
#     trades = generate_trades(symbol, time_horizon=10, risk_reward_ratio=2, success_rate=0.6, seed=42)
#     trades.to_csv(symbol + ".csv", index=False)
#     print(trades.to_string())




'''
How it interprets your inputs

Time Horizon: the maximum holding period in trading days. A trade is only valid if it hits its target or stop within that window.
Risk-Reward Ratio: reward divided by risk. A ratio of 2 puts the target at twice the stop distance.
Success Rate: the share of winners per side. A rate of 0.6 gives 6 winners and 4 losers among the 10 longs, and the same among the 10 shorts.'

'''

#Iterate over following parameters to generate trades for each combination:
symbols = symbols
time_horizons = [2,3,5]
reward_ratios = [1, 2, 3]
success_rates = [0.5, 0.6, 0.7]

import itertools
buckets = list(itertools.product(symbols, time_horizons, reward_ratios, success_rates))
print(buckets[0][0])  # Print first 5 combinations for verification


#Executing the generate_trades function for each symbol and saving the results to a CSV file
for bucket in buckets:
    sym, horizon, rr, sr = bucket
    try:
        trades = generate_trades(sym, time_horizon=horizon, risk_reward_ratio=rr, success_rate=sr, seed=42)
        trades.to_csv(f"trades_{sym}_{horizon}d_{rr}rr_{sr}sr.csv", index=False)
        print(f"Generated {len(trades)} trades for {sym} with horizon={horizon}, rr={rr}, sr={sr}")
    except Exception as e:
        print(f"Error generating trades for {sym} with horizon={horizon}, rr={rr}, sr={sr}: {e}")







#Strategeis to test the trades on:
'''
Bullish: Long Call, Bull Call Spread, Bull Put Spread, Covered Call, Jade Lizzard
Bearish: Long Put, Bear Call Spread, Bear Put Spread, Covered Put, Jade Lizzard


'''

# Create dictionary of strategies with their corresponding legs (option positions) and their expected outcomes. For example:
strategies = {'Buy':{
    "long_call": [('b-1-c'),('b-2-c'),('b-3-c'),('b-4-c'),('b-5-c')],
    "bull_call_spread": [('b-1-c', 's-2-c'), ('b-1-c', 's-3-c'), ('b-1-c', 's-4-c'), ('b-1-c', 's-5-c'), ('b-2-c', 's-3-c'), ('b-2-c', 's-4-c'), ('b-2-c', 's-5-c'), ('b-3-c', 's-4-c'), ('b-3-c', 's-5-c'), ('b-4-c', 's-5-c')],
    "buull_put_spread": [('b-1-p', 's-2-p'), ('b-1-p', 's-3-p'), ('b-1-p', 's-4-p'), ('b-1-p', 's-5-p'), ('b-2-p', 's-3-p'), ('b-2-p', 's-4-p'), ('b-2-p', 's-5-p'), ('b-3-p', 's-4-p'), ('b-3-p', 's-5-p'), ('b-4-p', 's-5-p')],
    "call_jade_lizzard": [('b-1-c', 's-2-c','s-2-c','b-3-c'), ('b-1-c', 's-2-c','s-2-c','b-4-c'), ('b-1-c', 's-2-c','s-2-c','b-5-c'), ('b-1-c', 's-3-c','s-3-c','b-5-c'), ('b-1-c', 's-3-c','s-3-c','b-4-c'), ('b-1-c', 's-4-c','s-4-c','b-5-c'), ('b-2-c', 's-3-c','s-3-c','b-5-c'), ('b-2-c', 's-3-c','s-3-c','b-4-c'),('b-2-c', 's-4-c','s-4-c','b-5-c'),('b-3-c', 's-4-c','s-4-c','b-5-c')]},
    'Sell':{
    "long_put": [('b-1-p'),('b-2-p'),('b-3-p'),('b-4-p'),('b-5-p')],
    "bear_put_spread": [('s-1-p', 'b-2-p'), ('s-1-p', 'b-3-p'), ('s-1-p', 'b-4-p'), ('s-1-p', 'b-5-p'), ('s-2-p', 'b-3-p'), ('s-2-p', 'b-4-p'), ('s-2-p', 'b-5-p'), ('s-3-p', 'b-4-p'), ('s-3-p', 'b-5-p'), ('s-4-p', 'b-5-p')],
    "bear_call_spread": [('s-1-c', 'b-2-c'), ('s-1-c', 'b-3-c'), ('s-1-c', 'b-4-c'), ('s-1-c', 'b-5-c'), ('s-2-c', 'b-3-c'), ('s-2-c', 'b-4-c'), ('s-2-c', 'b-5-c'), ('s-3-c', 'b-4-c'), ('s-3-c', 'b-5-c'), ('s-4-c', 'b-5-c')],
    "put_jade_lizzard": [('b-1-p', 's-2-p','s-2-p','b-3-p'), ('b-1-p', 's-2-p','s-2-p','b-4-p'), ('b-1-p', 's-2-p','s-2-p','b-5-p'), ('b-1-p', 's-3-p','s-3-p','b-5-p'), ('b-1-p', 's-3-p','s-3-p','b-4-p'), ('b-1-p', 's-4-p','s-4-p','b-5-p'), ('b-2-p', 's-3-p','s-3-p','b-5-p'), ('b-2-p', 's-3-p','s-3-p','b-4-p'),('b-2-p', 's-4-p','s-4-p','b-5-p'),('b-3-p', 's-4-p','s-4-p','b-5-p')]
    }
    }


'''

Steps to use the above code:

1. iterate over symbols and genrate trades for each symbol and bucket combinations
2. Download Bhavcopy and process precal using copi.py
3. Then overlay trades on Options with all the strrategies in either Buy or Sell dict
4. record the profit and loss for each trade  vs the underlying and every strategy used along with dte as column t X 365
5. divide the results in each quartile of expiry
6. Finally, find one optimal strategy for each bucket X Expiry quartile. 

'''
