import yfinance as yf
import pandas as pd
from datetime import datetime, timezone


def calculate_rsi(series: pd.Series, period: int = 14) -> float:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(window=period).mean()
    loss = (-delta.clip(upper=0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    latest = rsi.iloc[-1]
    return round(float(latest), 2) if pd.notna(latest) else 50.0


def get_stock_snapshot(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    hist = stock.history(period="3mo", interval="1d")

    if hist.empty or len(hist) < 2:
        raise ValueError(f"No market data found for ticker: {ticker}")

    current_price = round(float(hist["Close"].iloc[-1]), 2)
    prev_close = round(float(hist["Close"].iloc[-2]), 2)
    change_pct = round(((current_price - prev_close) / prev_close) * 100, 2)
    sma_20 = round(float(hist["Close"].tail(20).mean()), 2)
    rsi_14 = calculate_rsi(hist["Close"])

    # Build 3-month chart history for the frontend
    chart_history = [
        {
            "date": idx.strftime("%b %d"),
            "close": round(float(row["Close"]), 2),
        }
        for idx, row in hist.iterrows()
    ]

    info = stock.info or {}
    raw_news = stock.news or []

    articles = []
    for item in raw_news[:5]:
        content = item.get("content", item)
        title = content.get("title", "")
        publisher = (
            content.get("provider", {}).get("displayName")
            or item.get("publisher", "Market Wire")
        )
        pub_date = content.get("pubDate") or datetime.now(timezone.utc).isoformat()
        if title:
            articles.append({
                "title": title,
                "publisher": publisher,
                "published_at": pub_date,
            })

    return {
        "ticker": ticker.upper(),
        "name": info.get("shortName", ticker.upper()),
        "currency": info.get("currency", "USD"),
        "price": current_price,
        "change_pct": change_pct,
        "pe_ratio": round(float(info["trailingPE"]), 2) if info.get("trailingPE") else None,
        "market_cap": info.get("marketCap"),
        "sector": info.get("sector", "Unknown"),
        "technicals": {
            "rsi_14": rsi_14,
            "sma_20": sma_20,
            "above_sma_20": current_price > sma_20,
        },
        "chart_history": chart_history,
        "recent_news": articles,
    }