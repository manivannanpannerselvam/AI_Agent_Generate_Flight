"""
STEP 12, PART 2 - the web page behind the email link

Run from the project root:
    uv run uvicorn approval_app:app --app-dir step12_approve_from_email --port 8000

GET  /review/{token}   shows the flight and two buttons (safe: changes nothing)
POST /review/{token}   resumes the paused graph with yes / no

Why GET only shows buttons: mail scanners and browsers pre-open links.
If GET approved, a scanner could approve for you.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

sys.path.append(str(Path(__file__).resolve().parent))
load_dotenv()

from flight_agent_link import build_graph   # noqa: E402
from links import read_token                # noqa: E402

app = FastAPI()


def page(body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(f"<body style='font-family:sans-serif;max-width:480px;margin:40px auto'>{body}</body>", status)


def waiting_state(graph, thread_id: str):
    """The saved state if this run is paused at ask_approval, else None."""
    state = graph.get_state({"configurable": {"thread_id": thread_id}})
    return state if "ask_approval" in state.next else None


@app.get("/review/{token}")
def review(token: str):
    thread_id = read_token(token)                      # thread_id comes FROM THE LINK
    if not thread_id:
        return page("<h3>Invalid or expired link.</h3>", 400)
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        state = waiting_state(build_graph(saver), thread_id)
    if not state:
        return page("<h3>Already answered, or nothing is waiting.</h3>", 410)
    v = state.values
    return page(
        f"<h3>Approve this flight?</h3>"
        f"<p>{v['best']['airline']}, S${v['best']['price']}<br>"
        f"{v['source']} &rarr; {v['destination']} on {v['date']}</p>"
        f"<form method='post'>"
        f"<button name='answer' value='yes'>Approve</button> "
        f"<button name='answer' value='no'>Reject</button></form>"
    )


@app.post("/review/{token}")
def answer(token: str, answer: str = Form(...)):
    thread_id = read_token(token)
    if not thread_id or answer not in ("yes", "no"):
        return page("<h3>Invalid or expired link.</h3>", 400)
    with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
        graph = build_graph(saver)
        if not waiting_state(graph, thread_id):        # this is what makes it one-time
            return page("<h3>Already answered.</h3>", 410)
        out = graph.invoke(Command(resume=answer), {"configurable": {"thread_id": thread_id}})
    return page(f"<h3>{out['message']}</h3>")
