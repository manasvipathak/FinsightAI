import os
from typing import Optional
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL_ID = "gemini-3.5-flash-lite"


class CatalystBrief(BaseModel):
    headline: str = Field(description="One-sentence summary of the primary price driver.")
    bullet_points: list[str] = Field(description="2 to 3 factual bullets grounded strictly in the provided news.")
    sentiment: str = Field(description="One of: Bullish, Bearish, or Neutral")
    cited_sources: list[str] = Field(description="Exact publisher names used from the input news list.")


class ScreenerFilterAST(BaseModel):
    market: str = Field(description="US or IN")
    sector: Optional[str] = Field(default=None, description="Sector filter if specified, e.g., Technology")
    max_pe: Optional[float] = Field(default=None, description="Maximum trailing P/E ratio")
    min_change_pct: Optional[float] = Field(default=None, description="Minimum daily percent change")
    max_rsi: Optional[float] = Field(default=None, description="Maximum 14-day RSI (e.g. 30 for oversold)")
    explanation: str = Field(description="Plain-English confirmation of how the query was interpreted.")


import time
from google.genai.errors import APIError

def generate_catalyst_brief(snapshot: dict) -> CatalystBrief:
    prompt = f"""
    Analyze the following verified stock snapshot and recent news headlines.
    Rules:
    - Rely ONLY on the provided numbers and news headlines.
    - Do NOT invent events, numbers, or future price predictions.
    - If news does not explain the price move, state that the move appears driven by broader sector flow or technicals.

    Stock Data:
    {snapshot}
    """

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=MODEL_ID,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CatalystBrief,
                    temperature=0.2,
                ),
            )
            return CatalystBrief.model_validate_json(response.text)
        except APIError as e:
            if e.code == 503 and attempt < 2:
                time.sleep(2)
                continue
            break

    # Graceful fallback if Gemini is temporarily overloaded
    move_dir = "up" if snapshot["change_pct"] >= 0 else "down"
    return CatalystBrief(
        headline=f"{snapshot['ticker']} moved {move_dir} {snapshot['change_pct']}% (AI summary temporarily unavailable).",
        bullet_points=[
            f"Current price: {snapshot['price']} {snapshot['currency']} (RSI 14: {snapshot['technicals']['rsi_14']}).",
            "Live headlines were fetched, but Gemini returned a temporary 503 high-demand error.",
        ],
        sentiment="Bullish" if snapshot["change_pct"] > 0 else "Bearish" if snapshot["change_pct"] < 0 else "Neutral",
        cited_sources=[a["publisher"] for a in snapshot.get("recent_news", [])[:3]],
    )

def parse_nl_screener(user_query: str) -> ScreenerFilterAST:
    prompt = f"""
    Convert this natural language stock screener query into structured filter parameters.
    Default market to 'US' unless Indian stocks/NSE/BSE are mentioned (then 'IN').

    User Query: "{user_query}"
    """

    response = client.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ScreenerFilterAST,
            temperature=0.0,
        ),
    )
    return ScreenerFilterAST.model_validate_json(response.text)