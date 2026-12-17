import pandas as pd
import numpy as np
from datetime import datetime
import datetime as dt
import matplotlib.pyplot as plt
import json
import yfinance as yf
import datetime
import datetime as dt
import subprocess
import sys
import json
from itertools import product
from datetime import datetime
from py_vollib.black_scholes.greeks.analytical import delta, gamma, rho, theta, vega
import timeit
from py_vollib.black_scholes.implied_volatility import implied_volatility as iv

def precal(df):
    df = df[['TradDt', 'Sgmt', 'FinInstrmTp',
        'TckrSymb', 'SctySrs', 'XpryDt', 'StrkPric',
        'OptnTp', 'FinInstrmNm', 'OpnPric', 'HghPric', 'LwPric', 'ClsPric',
        'LastPric', 'PrvsClsgPric', 'UndrlygPric', 'SttlmPric', 'OpnIntrst',
        'ChngInOpnIntrst', 'TtlTradgVol', 'TtlTrfVal', 'TtlNbOfTxsExctd',
    'NewBrdLotQty'
    ]]

    df = df.rename(columns={'TradDt':'timestamp','TckrSymb':'symbol','XpryDt':'expiry_date','StrkPric':'strike','OptnTp':'option_type','ClsPric':'close','OpnIntrst':'open_interest','TtlTradgVol':'volume','UndrlygPric':'und','NewBrdLotQty':'lot_size'})
    df = df[df['volume']>0]
    df = df[df['open_interest']>0]
    df['timestamp'] = df['timestamp'].apply(pd.Timestamp)
    df['timestamp'] = pd.to_datetime(df['timestamp'], format='%Y-%m-%d')
    df['timestamp'] = df['timestamp'].map(dt.datetime.toordinal)
    df['expiry_date'] = df['expiry_date'].apply(pd.Timestamp)
    df['expiry_date'] = pd.to_datetime(df['expiry_date'], format='%Y-%m-%d')
    df['expiry_date'] = df['expiry_date'].map(dt.datetime.toordinal)
    min_mon = df['expiry_date'][df['symbol']=='RELIANCE'].min()
    min_nifty= df['expiry_date'][df['symbol']=='NIFTY'].min()
    min_banknifty = df['expiry_date'][df['symbol']=='BANKNIFTY'].min()
    min_mon2 = df['expiry_date'][(df['symbol']=='RELIANCE')& (df['expiry_date']>min_mon)].min()
    min_nifty2= df['expiry_date'][(df['symbol']=='NIFTY')& (df['expiry_date']>min_nifty)].min()
    min_banknifty2 = df['expiry_date'][(df['symbol']=='BANKNIFTY')& (df['expiry_date']>min_banknifty)].min()    
    expiry_list = [min_mon,min_nifty,min_banknifty,min_mon2,min_nifty2,min_banknifty2]
    df = df[df['expiry_date'].isin(expiry_list)]
    df = df[df['option_type'].isin(['CE','PE'])]  
    df['strike_diff'] = df['strike']-df['und']
    df = df.groupby(['symbol','expiry_date','option_type']).apply(lambda x: x.loc[x['strike_diff'].abs().nsmallest(5).index]).reset_index(drop=True)        
    df = df.sort_values(by=['symbol','expiry_date','option_type','strike'],ascending=[True,True,True,True])
    df['strike_number'] = df.groupby(['symbol','expiry_date','option_type']).cumcount()+1
    df['t'] = np.where(df['expiry_date']>df['timestamp'],(df['expiry_date']-df['timestamp'])/365,1/365)
    df['close']= np.where(df['option_type']=='CE',np.where((df['close']+df['strike'])<df['und'],df['und']-df['strike']+0.05,df['close']),df['close'])
    df['close']= np.where(df['option_type']=='PE',np.where((df['close']+df['und'])<df['strike'],df['strike']-df['und']+0.05,df['close']),df['close'])
    df['option_type'] = np.where(df['option_type']=='CE','c','p')
    #calculate implied volatility and greeks
    vec_iv = np.vectorize(iv)
    df['iv'] = vec_iv(df['close'],df['und'], df['strike'], df['t'], 0, df['option_type'])
    df['iv'] = df['iv'].replace(0, np.nan).ffill().bfill() #handling zeros
    vec_delta = np.vectorize(delta)
    vec_gamma = np.vectorize(gamma)
    vec_theta = np.vectorize(theta)
    vec_vega = np.vectorize(vega)
    vec_rho = np.vectorize(rho)
    df["delta"] = vec_delta(df["option_type"], df["und"], df["strike"], df["t"], 0, df["iv"])
    df["gamma"] = vec_gamma(df["option_type"], df["und"], df["strike"], df["t"], 0, df["iv"])
    df["theta"] = vec_theta(df["option_type"], df["und"], df["strike"], df["t"], 0, df["iv"])
    df["vega"] = vec_vega(df["option_type"], df["und"], df["strike"], df["t"], 0, df["iv"])
    return df


#region trade date
def fetch_data(symbol):
    ticker = symbol
    data = yf.Ticker(ticker)
    df = data.history(period="2y", interval="1d")
    df = df.reset_index() 
    df['Date'] = df['Date'].map(dt.datetime.toordinal)
    df = df[['Date','Open','High','Low','Close']]
    return df

df = fetch_data("^NSEI")
td = list(df['Date'])
#td = td[200:]

# Save the list to a local file
with open("td.json", "w") as file:
    json.dump(td, file)

# To load it back later:
with open("td.json", "r") as file:
    loaded_list = json.load(file)

# print(len(loaded_list))
#endregion



#region download bhavcopy
with open("td.json", "r") as file:
    loaded_list = json.load(file)
loaded_list = td[-200:]
incomplete = list()
bhav = pd.DataFrame()
for i in range(len(loaded_list)):
    d = dt.datetime.fromordinal(loaded_list[i]).strftime('%d-%m-%Y')
    ed = dt.datetime.fromordinal(loaded_list[i]).strftime('%Y%m%d')

    # 1. Define the exact command as a list of strings
    command = [sys.executable, "eod_bhav.py", "--date", d]

    print(f"Executing: {' '.join(command)}")

    try:
        # 2. Execute the command and wait for it to finish
        result = subprocess.run(
            command, 
            check=True,          # Raises an error if nse_fo_bhavcopy.py fails
            text=True            # Ensures output is treated as text, not bytes
        )
        print("✅ Command executed successfully!")
        
        n = 'fo_bhavcopy_' + ed + '.csv'
        df = pd.read_csv(n)
        df = precal(df)          
        bhav = pd.concat([bhav,df])
    except subprocess.CalledProcessError as e:
        incomplete.append(d)
        print(f"Error occurred while running the script: {e}")
bhav.to_parquet('fo_bhavcopy.parquet',index=False)
#endregion



#region pre-cal base data
# df = bhav
# df = pd.read_csv('fo_bhavcopy_20250404.csv')


# df = precal(df)
# # print(df[df['symbol']=='RELIANCE'])
# df.to_csv('test.csv',index=False)
#endregion





#region save csv in subfolder


# df = pd.DataFrame({'a':[1],'b':[2]})
# df.to_csv('./raw_bhav/test.csv',index=False)
