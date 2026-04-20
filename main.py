import time
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime

from config import TELEGRAM_TOKEN, CHAT_ID

print("🚀 A+ SNIPER FLOW BOT RUNNING...")

# ---------------- SETTINGS ---------------- #
SYMBOLS = ["SPY", "QQQ"]
COOLDOWN = 1200  # 20 min
last_alert = {s: 0 for s in SYMBOLS}


# ---------------- TELEGRAM ---------------- #
def send_telegram(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": CHAT_ID, "text": msg})
    except Exception as e:
        print("Telegram Error:", e)


# ---------------- DATA ---------------- #
def get_data(symbol):
    df = yf.download(symbol, period="1d", interval="1m", progress=False)

    if df.empty:
        return df

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.rename(columns={"Close": "close", "Volume": "volume"})
    df = df.dropna()

    return df


# ---------------- INDICATORS ---------------- #
def rsi(df, period=14):
    delta = df['close'].diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = -delta.clip(upper=0).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def vwap(df):
    pv = (df['close'] * df['volume']).cumsum()
    vol = df['volume'].cumsum()
    return pv / vol


def vol_spike(volume):
    return volume.iloc[-1] / volume.rolling(20).mean().iloc[-1]


# ---------------- SNIPER CONFIRMATION ---------------- #
def sniper_confirmation(df, direction, vwap_value):
    last = df.iloc[-1]
    prev = df.iloc[-2]

    last_close = last["close"]
    prev_close = prev["close"]

    dist = abs(last_close - vwap_value)

    if direction == "CALL":
        return (
            prev_close < last_close and
            last_close > vwap_value and
            dist < 0.8 and
            last_close > df["close"].iloc[-5:].min()
        )

    if direction == "PUT":
        return (
            prev_close > last_close and
            last_close < vwap_value and
            dist < 0.8 and
            last_close < df["close"].iloc[-5:].max()
        )

    return False


# ---------------- STRIKE ---------------- #
def get_strike(symbol, price, direction):
    strike = round(price)

    if direction == "CALL":
        strike -= 1
    elif direction == "PUT":
        strike += 1

    today = datetime.now().strftime("%m/%d")

    return f"{symbol} {strike}{'C' if direction=='CALL' else 'P'} {today}"


# ---------------- RISK + SCALING ---------------- #
def build_trade(direction, price, vwap_value):
    entry = price

    if direction == "CALL":
        stop = min(vwap_value, price - 0.7)
        risk = entry - stop

        tp1 = entry + risk * 1.0
        tp2 = entry + risk * 2.0
        tp3 = entry + risk * 3.0

    else:
        stop = max(vwap_value, price + 0.7)
        risk = stop - entry

        tp1 = entry - risk * 1.0
        tp2 = entry - risk * 2.0
        tp3 = entry - risk * 3.0

    rr = round(abs((tp2 - entry) / (entry - stop)), 2)

    return entry, stop, tp1, tp2, tp3, rr


# ---------------- TIME FILTER ---------------- #
def valid_time():
    now = datetime.now()
    hour = now.hour

    return (
        (9 <= hour < 11) or
        (13 <= hour < 15)
    )


# ---------------- MAIN LOOP ---------------- #
while True:
    for symbol in SYMBOLS:
        try:
            df = get_data(symbol)

            if df.empty or len(df) < 50:
                continue

            price = float(df["close"].iloc[-1])
            vw = float(vwap(df).iloc[-1])
            r = float(rsi(df).iloc[-1])
            vol = float(vol_spike(df["volume"]))

            pre_high = df["close"].iloc[:30].max()
            pre_low = df["close"].iloc[:30].min()

            distance = abs(price - vw)
            now = time.time()

            if not valid_time():
                continue

            # ---------------- CALL ---------------- #
            if (
                price > vw and
                price > pre_high and
                r > 60 and
                vol > 1.8 and
                distance > 0.3 and
                sniper_confirmation(df, "CALL", vw) and
                (now - last_alert[symbol] > COOLDOWN)
            ):
                option = get_strike(symbol, price, "CALL")
                entry, stop, tp1, tp2, tp3, rr = build_trade("CALL", price, vw)

                msg = f"""
🟢 A+ CALL (SNIPER)

{option}

🎯 Entry: {round(entry,2)}
🛑 Stop: {round(stop,2)}

💰 TP1: {round(tp1,2)} (50%)
💰 TP2: {round(tp2,2)} (30%)
🚀 Runner: {round(tp3,2)}

RR: {rr}

VWAP Hold ✅
Structure Break ✅
RSI: {round(r,1)}
Volume: {round(vol,2)}

📈 Plan:
• Move stop to breakeven at TP1
• Secure profits at TP2
• Let runner go

🔥 CONFIRMED MOMENTUM
"""
                send_telegram(msg)
                last_alert[symbol] = now

            # ---------------- PUT ---------------- #
            if (
                price < vw and
                price < pre_low and
                r < 40 and
                vol > 1.8 and
                distance > 0.3 and
                sniper_confirmation(df, "PUT", vw) and
                (now - last_alert[symbol] > COOLDOWN)
            ):
                option = get_strike(symbol, price, "PUT")
                entry, stop, tp1, tp2, tp3, rr = build_trade("PUT", price, vw)

                msg = f"""
🔴 A+ PUT (SNIPER)

{option}

🎯 Entry: {round(entry,2)}
🛑 Stop: {round(stop,2)}

💰 TP1: {round(tp1,2)} (50%)
💰 TP2: {round(tp2,2)} (30%)
🚀 Runner: {round(tp3,2)}

RR: {rr}

VWAP Breakdown ❌
Structure Break ❌
RSI: {round(r,1)}
Volume: {round(vol,2)}

📉 Plan:
• Move stop to breakeven at TP1
• Secure profits at TP2
• Let runner go

🔥 CONFIRMED BREAKDOWN
"""
                send_telegram(msg)
                last_alert[symbol] = now

        except Exception as e:
            print(f"Error ({symbol}):", e)

    time.sleep(60)