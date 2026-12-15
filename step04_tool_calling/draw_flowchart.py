"""Draws flowchart.png for flight_agent_tools.py.
Run:  uv run --with matplotlib python step04_tool_calling/draw_flowchart.py
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, FancyArrowPatch

fig, ax = plt.subplots(figsize=(13, 11))
ax.set_xlim(0, 13); ax.set_ylim(0, 11); ax.axis("off")

BLUE, GREEN, ORANGE, GREY, RED = "#dbe9ff", "#d9f2d9", "#ffe8c2", "#eeeeee", "#ffd6d6"

def box(x, y, w, h, text, color, bold=False):
    ax.add_patch(FancyBboxPatch((x - w/2, y - h/2), w, h, boxstyle="round,pad=0.05",
                                fc=color, ec="#333", lw=1.5))
    ax.text(x, y, text, ha="center", va="center", fontsize=10,
            fontweight="bold" if bold else "normal")

def diamond(x, y, w, h, text, color):
    ax.add_patch(Polygon([(x, y+h/2), (x+w/2, y), (x, y-h/2), (x-w/2, y)],
                         fc=color, ec="#333", lw=1.5))
    ax.text(x, y, text, ha="center", va="center", fontsize=10, fontweight="bold")

def arrow(p1, p2, label=None, lx=0, ly=0, rad=0.0, color="#333"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=18, lw=1.8,
                                 color=color, connectionstyle=f"arc3,rad={rad}"))
    if label:
        mx, my = (p1[0]+p2[0])/2 + lx, (p1[1]+p2[1])/2 + ly
        ax.text(mx, my, label, fontsize=10, fontweight="bold", color=color,
                ha="center", va="center", bbox=dict(fc="white", ec="none", pad=1))

ax.text(6.5, 10.6, "flight_agent_tools.py  -  Agent loop (tool calling)",
        ha="center", fontsize=15, fontweight="bold")

# main column x=4.5
box(4.5, 9.7, 4.2, 0.6, "START\nuser message in state['messages']", GREY, True)
box(4.5, 8.2, 4.4, 1.3,
    "agent node  (LLM = Gemini)\n1. add system prompt (today's date, rules)\n"
    "2. llm_with_tools.invoke(system + all messages)\n3. append the reply to messages", BLUE)
diamond(4.5, 6.2, 4.2, 1.7, "Did the LLM reply\nwith tool_calls?\n(tools_condition)", ORANGE)
box(4.5, 4.0, 4.4, 1.5,
    "tools node  (ToolNode)\nruns search_flights(source, destination, date)\n"
    "looks up MOCK_DB[(SRC, DST)]\nreturns flights list  ([] if route not found)\nappends ToolMessage", GREEN)
box(10.3, 6.2, 3.6, 1.5,
    "END\nLLM reply is the final answer:\nairline, price, stops, link\nOR a question / chat reply", GREY, True)

arrow((4.5, 9.4), (4.5, 8.85))
arrow((4.5, 7.55), (4.5, 7.05))
arrow((4.5, 5.35), (4.5, 4.75), "YES", lx=0.4, color="#1a7f1a")
arrow((6.6, 6.2), (8.5, 6.2), "NO", ly=0.3, color="#b30000")
# loop back: tools -> agent (elbow line, arrowhead into agent)
ax.plot([2.25, 1.6, 1.6], [4.0, 4.0, 8.2], color="#6a1b9a", lw=1.8)
arrow((1.6, 8.2), (2.3, 8.2), color="#6a1b9a")
ax.text(0.8, 6.2, "LOOP BACK\ntool result\ngoes back\nto the LLM", ha="center", va="center",
        fontsize=10, fontweight="bold", color="#6a1b9a")

# 3 test cases
y0 = 2.35
ax.text(0.4, y0 + 0.2, "The 3 test cases in the code - which path each takes", fontsize=12, fontweight="bold")
rows = [
    ("1. 'cheapest direct flight from Chennai to Delhi next Friday'",
     "agent -> tool_calls (MAA, DEL, date) -> tools -> agent -> END  (answer: cheapest direct flight)", GREEN),
    ("2. 'hi, what can you do?'",
     "agent -> no tool_calls -> END  (LLM just chats, tool never runs)", BLUE),
    ("3. 'find me a flight to Delhi'",
     "agent -> no tool_calls -> END  (LLM asks for missing source / date instead of guessing)", ORANGE),
]
for i, (q, path, c) in enumerate(rows):
    yy = y0 - 0.55 - i * 0.62
    ax.add_patch(FancyBboxPatch((0.4, yy - 0.25), 12.2, 0.55, boxstyle="round,pad=0.02", fc=c, ec="#555"))
    ax.text(0.55, yy + 0.12, q, fontsize=9.5, fontweight="bold", va="center")
    ax.text(0.55, yy - 0.12, path, fontsize=9.5, va="center")

out = Path(__file__).with_name("flowchart.png")
fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
print("saved", out)
