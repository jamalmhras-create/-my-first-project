
import requests, pandas as pd, numpy as np, json, time
from ta.trend import EMAIndicator, MACD
from ta.momentum import RSIIndicator
from ta.volatility import AverageTrueRange
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import os

TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
CHAT_ID = "YOUR_CHAT_ID"

# تنظیمات
MAX_SYMBOLS = 200
TIMEFRAME = "5m"
BASE_URL = "https://fapi.binance.com"
LEVERAGE = 3
RISK = 0.015

def fetch_symbols():
    url = f"{BASE_URL}/fapi/v1/exchangeInfo"
    res = requests.get(url)
    symbols = [s["symbol"] for s in res.json()["symbols"] if s["quoteAsset"] == "USDT" and s["status"] == "TRADING"]
    return sorted(symbols)[:MAX_SYMBOLS]

def get_klines(symbol, interval, limit=100):
    url = f"{BASE_URL}/fapi/v1/klines?symbol={symbol}&interval={interval}&limit={limit}"
    res = requests.get(url)
    if res.status_code == 200:
        return pd.DataFrame(res.json(), columns=[
            "open_time","open","high","low","close","volume",
            "close_time","qav","trades","taker_base_vol","taker_quote_vol","ignore"
        ])
    return None

def analyze(symbol):
    df = get_klines(symbol, TIMEFRAME)
    if df is None or len(df) < 55:
        return None
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)

    ema20 = EMAIndicator(df["close"], 20).ema_indicator()
    ema50 = EMAIndicator(df["close"], 50).ema_indicator()
    ema200 = EMAIndicator(df["close"], 200, fillna=True).ema_indicator()
    rsi = RSIIndicator(df["close"], 14).rsi()
    macd = MACD(df["close"]).macd_diff()
    atr = AverageTrueRange(df["high"], df["low"], df["close"], window=14).average_true_range()

    trend = "long" if df["close"].iloc[-1] > ema200.iloc[-1] else "short"

    score = 0
    if ema20.iloc[-1] > ema50.iloc[-1]:
        score += 1
    if rsi.iloc[-1] > 60 or rsi.iloc[-1] < 40:
        score += 1
    if macd.iloc[-1] > 0 or macd.iloc[-1] < 0:
        score += 1

    direction = None
    if score >= 2:
        if trend == "long" and ema20.iloc[-1] > ema50.iloc[-1] and rsi.iloc[-1] > 60 and macd.iloc[-1] > 0:
            direction = "LONG"
        elif trend == "short" and ema20.iloc[-1] < ema50.iloc[-1] and rsi.iloc[-1] < 40 and macd.iloc[-1] < 0:
            direction = "SHORT"

    if direction:
        price = df["close"].iloc[-1]
        atr_val = atr.iloc[-1]
        sl = price - atr_val if direction == "LONG" else price + atr_val
        tp = price + atr_val * 1.5 if direction == "LONG" else price - atr_val * 1.5
        return {
            "symbol": symbol,
            "type": direction,
            "price": round(price, 4),
            "tp": round(tp, 4),
            "sl": round(sl, 4),
            "rsi": round(rsi.iloc[-1], 2),
            "macd": round(macd.iloc[-1], 5),
            "score": score
        }
    return None

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"}
    requests.post(url, data=payload)

def main():
    symbols = fetch_symbols()
    results = []
    with ThreadPoolExecutor(max_workers=30) as executor:
        futures = [executor.submit(analyze, sym) for sym in symbols]
        for f in futures:
            result = f.result()
            if result:
                results.append(result)

    if results:
        results.sort(key=lambda x: x["score"], reverse=True)
        top = results[:3]
        text = "📊 <b>۳ سیگنال قوی بازار:</b>

"
        for s in top:
            emoji = "🟢" if s["type"] == "LONG" else "🔴"
            text += f"""{emoji} <b>{s['symbol']}</b>
📈 نوع: {s['type']}
💰 قیمت: {s['price']}
🎯 حد سود: {s['tp']} | 🛑 حد ضرر: {s['sl']}
📊 RSI: {s['rsi']} | MACD: {s['macd']}
🏅 امتیاز: {s['score']}

"""
        send_telegram(text)
    else:
        send_telegram("⛔️ هیچ سیگنال مناسبی یافت نشد.")

if __name__ == "__main__":
    main()
