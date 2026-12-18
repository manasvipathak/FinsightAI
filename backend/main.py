from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import yfinance as yf

app = FastAPI(title="FinsightAI API", version="1.0.0")

# Allow Vercel frontend (and local dev) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def calculate_rsi(series, period: int = 14) -> float:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(window=period).mean()
    loss = (-delta.clip(upper=0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    val = rsi.dropna()
    return round(float(val.iloc[-1]), 2) if not val.empty else 50.0


@app.get("/")
def root():
    return {
        "status": "online",
        "service": "FinsightAI API",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/stock/{ticker}")
def get_stock(ticker: str):
    symbol = ticker.strip().upper()
    if not symbol:
        raise HTTPException(status_code=400, detail="Ticker symbol is required")

    try:
        stock = yf.Ticker(symbol)
        hist = stock.history(period="3mo")

        if hist is None or hist.empty:
            raise HTTPException(
                status_code=404, detail=f"No market data found for {symbol}"
            )

        info = stock.info or {}
        closes = hist["Close"].dropna()

        current_price = float(closes.iloc[-1])
        prev_close = float(closes.iloc[-2]) if len(closes) > 1 else current_price
        change = current_price - prev_close
        change_pct = (change / prev_close * 100) if prev_close else 0.0

        # Technicals
        sma_20_val = float(closes.rolling(window=20).mean().dropna().iloc[-1]) if len(closes) >= 20 else current_price
        above_sma_20 = current_price >= sma_20_val
        rsi_14 = calculate_rsi(closes, 14) if len(closes) >= 15 else 50.0

        chart_history = [
            {"date": idx.strftime("%Y-%m-%d"), "price": round(float(val), 2), "close": round(float(val), 2)}
            for idx, val in closes.items()
        ]

        company_name = info.get("shortName") or info.get("longName") or symbol
        sector = info.get("sector") or "Equity"
        currency = info.get("currency") or ("INR" if symbol.endswith(".NS") or symbol.endswith(".BO") else "USD")
        curr_sym = "₹" if currency == "INR" else "$"
        pe_ratio = info.get("trailingPE")
        pe_rounded = round(float(pe_ratio), 2) if isinstance(pe_ratio, (int, float)) else None

        # Rule-based AI brief
        if change_pct >= 0 and above_sma_20:
            sentiment = "Bullish"
            headline = f"{company_name} shows short-term upward momentum above its 20-day average."
        elif change_pct < 0 and not above_sma_20:
            sentiment = "Bearish"
            headline = f"{company_name} is trading below its 20-day average with near-term selling pressure."
        else:
            sentiment = "Neutral"
            headline = f"{company_name} is trading mixed near key short-term technical levels."

        bullets = [
            f"Latest price: {curr_sym}{round(current_price, 2)} ({'+' if change_pct >= 0 else ''}{round(change_pct, 2)}% today).",
            f"RSI (14): {rsi_14} — {'oversold zone' if rsi_14 < 30 else 'overbought zone' if rsi_14 > 70 else 'balanced momentum'}.",
            f"20-day SMA: {curr_sym}{round(sma_20_val, 2)} (currently {'above' if above_sma_20 else 'below'} average).",
        ]

        market_data = {
            "ticker": symbol,
            "name": company_name,
            "sector": sector,
            "currency": currency,
            "price": round(current_price, 2),
            "change": round(change, 2),
            "change_pct": round(change_pct, 2),
            "pe_ratio": pe_rounded,
            "market_cap": info.get("marketCap"),
            "technicals": {
                "rsi_14": rsi_14,
                "sma_20": round(sma_20_val, 2),
                "above_sma_20": above_sma_20,
            },
            "chart_history": chart_history,
        }

        ai_brief = {
            "sentiment": sentiment,
            "headline": headline,
            "bullet_points": bullets,
            "cited_sources": ["Yahoo Finance (yfinance)"],
        }

        # Return both nested (market_data / ai_brief) and top-level aliases for safety
        return {
            "market_data": market_data,
            "ai_brief": ai_brief,
            "data": market_data,
            "ai": ai_brief,
            **market_data,
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Failed to fetch data for {symbol}: {str(exc)}"
        )
