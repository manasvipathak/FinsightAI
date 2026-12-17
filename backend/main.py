from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from market_data import get_stock_snapshot
from ai_engine import generate_catalyst_brief, parse_nl_screener

app = FastAPI(title="FinsightAI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WATCHLISTS = {
    "US": ["NVDA", "AAPL", "MSFT", "AMD", "TSLA"],
    "IN": ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "TATAMOTORS.NS"],
}


class ScreenerRequest(BaseModel):
    query: str


@app.get("/api/stock/{ticker}")
def analyze_stock(ticker: str):
    try:
        snapshot = get_stock_snapshot(ticker)
        ai_brief = generate_catalyst_brief(snapshot)
        return {
            "market_data": snapshot,
            "ai_brief": ai_brief.model_dump(),
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@app.post("/api/screener")
def run_nl_screener(req: ScreenerRequest):
    ast = parse_nl_screener(req.query)
    tickers = WATCHLISTS.get(ast.market.upper(), WATCHLISTS["US"])
    matches = []

    for symbol in tickers:
        try:
            snap = get_stock_snapshot(symbol)
            if ast.sector and ast.sector.lower() not in snap["sector"].lower():
                continue
            if ast.max_pe is not None and (snap["pe_ratio"] is None or snap["pe_ratio"] > ast.max_pe):
                continue
            if ast.min_change_pct is not None and snap["change_pct"] < ast.min_change_pct:
                continue
            if ast.max_rsi is not None and snap["technicals"]["rsi_14"] > ast.max_rsi:
                continue
            matches.append(snap)
        except Exception:
            continue

    return {
        "verified_ast": ast.model_dump(),
        "count": len(matches),
        "results": matches,
    }