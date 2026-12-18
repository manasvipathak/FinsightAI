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

        chart = [
            {"date": idx.strftime("%Y-%m-%d"), "close": round(float(val), 2)}
            for idx, val in closes.items()
        ]

        company_name = info.get("shortName") or info.get("longName") or symbol
        sector = info.get("sector", "N/A")
        currency = info.get("currency", "USD")
        market_cap = info.get("marketCap")
        pe_ratio = info.get("trailingPE")
        high_52w = info.get("fiftyTwoWeekHigh")
        low_52w = info.get("fiftyTwoWeekLow")

        brief = (
            f"{company_name} ({symbol}) is trading at {round(current_price, 2)} {currency} "
            f"({'+' if change >= 0 else ''}{round(change_pct, 2)}% vs previous close)."
        )

        return {
            "ticker": symbol,
            "name": company_name,
            "sector": sector,
            "currency": currency,
            "price": round(current_price, 2),
            "change": round(change, 2),
            "change_percent": round(change_pct, 2),
            "market_cap": market_cap,
            "pe_ratio": round(pe_ratio, 2) if isinstance(pe_ratio, (int, float)) else None,
            "high_52w": round(high_52w, 2) if isinstance(high_52w, (int, float)) else None,
            "low_52w": round(low_52w, 2) if isinstance(low_52w, (int, float)) else None,
            "brief": brief,
            "history": chart,
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Failed to fetch data for {symbol}: {str(exc)}"
        )
