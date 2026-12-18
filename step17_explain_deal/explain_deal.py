"""
STEP 17a - explain a deal in plain language (grounding)

Run from the project root:
    uv run python step17_explain_deal/explain_deal.py

    facts (Python) -> prompt -> LLM -> check numbers -> OK: use the text
                                                     -> not OK / LLM down: use a plain template

KEY CONCEPTS
------------
1. GROUNDING: Python computes every number. The LLM only turns them into words.
   LLMs are bad at arithmetic and happily invent facts, so we never ask it to calculate.
2. GUARDRAIL: after the LLM answers, we check that every number in its text is one of our facts.
   One invented number and we throw the text away.
3. FALLBACK: if the LLM is down, out of quota, or fails the check, the user still gets a
   correct (plainer) message. The LLM makes the email nicer; it must never be needed.

Uses 1 Gemini call per run. No SerpApi search, no database, no email.
"""
import re

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

_llm = None


def get_llm():
    """Created on first use, so importing this file never fails when the key is missing
    (the website imports it too). Same model as Step 03. temperature=0 = as predictable as possible."""
    global _llm
    if _llm is None:
        _llm = ChatGoogleGenerativeAI(model="gemini-flash-lite-latest", temperature=0, max_retries=2, timeout=60)
    return _llm


# ---------------- 1. FACTS: plain Python, no LLM ----------------
def build_facts(today_price: int, past_prices: list[int], min_price: int, max_price: int) -> dict:
    """past_prices = the cheapest fare found on each earlier day."""
    average = round(sum(past_prices) / len(past_prices))
    lowest_before = min(past_prices)
    return {
        "today_price": today_price,
        "days_tracked": len(past_prices),
        "average_price": average,
        "lowest_before": lowest_before,
        "below_average_by": average - today_price,          # negative = more expensive than usual
        "is_new_low": today_price < lowest_before,
        # Python decides the verdict, so the LLM does not have to work it out
        "verdict": ("new low" if today_price < lowest_before
                    else "below average" if today_price < average else "above average"),
        "your_range": f"{min_price}-{max_price}",
    }


# ---------------- 2. PROMPT + LLM ----------------
def ask_llm(facts: dict, airline: str, route: str) -> str:
    prompt = (
        "You write one short note for a flight price alert email.\n"
        "Write 2 or 3 plain sentences saying whether this fare is a good deal.\n"
        "Say clearly whether it is a good deal, using the verdict in FACTS. Write prices as S$ followed by the number.\n"
        "Use ONLY the numbers in FACTS below. Do not calculate anything new, "
        "do not mention any other number, and do not promise the price will change.\n\n"
        f"Route: {route}\nAirline: {airline}\nFACTS: {facts}\n"
    )
    reply = get_llm().invoke(prompt)
    # reply.content can be a list of blocks (Gemini), reply.text is always just the words
    return str(reply.text).strip()


# ---------------- 3. GUARDRAIL: every number must come from the facts ----------------
def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


def text_is_grounded(text: str, facts: dict, airline: str) -> bool:
    allowed = numbers_in(str(facts)) | numbers_in(airline)
    invented = numbers_in(text) - allowed
    if invented:
        print(f"  guardrail: REJECTED, numbers not in the facts: {sorted(invented)}")
    return not invented


# ---------------- 4. FALLBACK: no LLM needed ----------------
def template_text(facts: dict) -> str:
    if facts["is_new_low"]:
        return f"S${facts['today_price']} is the lowest fare we have seen in {facts['days_tracked']} days of watching."
    diff = facts["below_average_by"]
    where = f"S${diff} below" if diff >= 0 else f"S${-diff} above"
    return f"S${facts['today_price']} is {where} the average of S${facts['average_price']}."


# ---------------- 5. put it together ----------------
def explain_deal(today_price, past_prices, min_price, max_price, airline, route) -> str:
    facts = build_facts(today_price, past_prices, min_price, max_price)
    print(f"  facts (Python):  {facts}")
    try:
        text = ask_llm(facts, airline, route)
        print(f"  LLM said:        {text}")
        if text_is_grounded(text, facts, airline):
            return text
    except Exception as e:                       # never let the LLM break the alert
        print(f"  LLM failed ({type(e).__name__}), using the template")
    return template_text(facts)


# ---------------- 6. NO HISTORY YET: compare with today's other options ----------------
def build_today_facts(price: int, today_prices: list[int], min_price: int, max_price: int) -> dict:
    ranked = sorted(today_prices)
    rank = ranked.index(price) + 1                       # 1 = cheapest
    return {
        "today_price": price,
        "options_today": len(ranked),
        "rank_today": rank,
        "cheapest_today": ranked[0],
        "dearest_today": ranked[-1],
        "below_your_max_by": max_price - price,
        "your_range": f"{min_price}-{max_price}",
        "verdict": "cheapest option today" if rank == 1 else "not the cheapest option today",
    }


def template_today_text(facts: dict) -> str:
    if facts["rank_today"] == 1:
        return f"S${facts['today_price']} is the cheapest of today's {facts['options_today']} options."
    return (f"S${facts['today_price']} is number {facts['rank_today']} of today's {facts['options_today']} options "
            f"(cheapest: S${facts['cheapest_today']}).")


def explain_today(price, today_prices, min_price, max_price, airline, route) -> str:
    """Same idea as explain_deal (facts -> LLM -> number check -> template), for a watch with no history yet."""
    facts = build_today_facts(price, today_prices, min_price, max_price)
    print(f"  facts (Python):  {facts}")
    try:
        text = ask_llm(facts, airline, route)
        print(f"  LLM said:        {text}")
        if text_is_grounded(text, facts, airline):
            return text
    except Exception as e:
        print(f"  LLM failed ({type(e).__name__}), using the template")
    return template_today_text(facts)


if __name__ == "__main__":
    history = [352, 340, 345, 330, 360, 348, 335, 341, 350, 338, 344, 339]   # 12 earlier days (made up)

    print("\nCase 1: a real bargain")
    print("  FINAL:", explain_deal(298, history, 100, 400, "IndiGo", "SIN -> TRZ"))

    print("\nCase 2: in range, but pricier than usual")
    print("  FINAL:", explain_deal(358, history, 100, 400, "Scoot", "SIN -> TRZ"))
