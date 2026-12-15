"""
The shared look of every page: sky background, header, cards, buttons, message cards.
Pages build their own inner HTML (escaping any user text themselves) and call layout().

    layout(inner_html)                       -> a full HTML page
    message(kind, title, text_html, button)  -> a centered message card (kind: good | info | warn | off)
"""

PLANE = ('<svg viewBox="0 0 24 24" fill="#fff"><path d="M21 16v-2l-8-5V3.5A1.5 1.5 0 0 0 11.5 2 1.5 1.5 0 0 0 10 3.5V9l-8 5v2l8-2.5'
         'V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>')

ICONS = {
    "good": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    "info": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3.5 7l8.5 6 8.5-6"/></svg>',
    "warn": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8v5"/><circle cx="12" cy="16.5" r=".6" fill="currentColor"/><path d="M10.3 3.9L2.4 17.5A2 2 0 0 0 4.1 20.5h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>',
    "off": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M6 6l12 12"/></svg>',
}

STYLE = """
:root { --ink:#10233f; --muted:#5b6b82; --brand:#1d5fd6; --accent:#ff8a3d; --accent2:#ff5f6d; --ok:#14935a; --bad:#c9364a; }
* { box-sizing: border-box; }
body { margin:0; min-height:100vh; color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  background:
    radial-gradient(ellipse 60% 30% at 15% 78%, rgba(255,255,255,.55), transparent 70%),
    radial-gradient(ellipse 50% 26% at 85% 66%, rgba(255,255,255,.45), transparent 70%),
    radial-gradient(ellipse 40% 20% at 55% 92%, rgba(255,255,255,.5), transparent 70%),
    linear-gradient(180deg,#0a2e6e 0%,#1d5fd6 38%,#6fb1ff 64%,#ffc58a 88%,#ffa56b 100%);
  background-attachment: fixed; }
.sky { position:fixed; inset:0; pointer-events:none; overflow:hidden; z-index:0; }
.sky svg { position:absolute; }
.path { left:-2%; bottom:3%; width:104%; opacity:.9; }
.plane-big { right:6%; top:10%; width:220px; opacity:.22; transform:rotate(-12deg); }
main { position:relative; z-index:1; max-width:600px; margin:0 auto; padding:36px 18px 60px; }
header { color:#fff; text-align:center; margin-bottom:22px; text-shadow:0 2px 14px rgba(5,25,70,.45); }
.logo { display:inline-flex; align-items:center; gap:10px; font-weight:800; font-size:28px; letter-spacing:.3px; }
.logo svg { width:34px; height:34px; }
header p { margin:12px auto 0; max-width:480px; font-size:16px; line-height:1.55; font-weight:500; padding:12px 18px;
  border-radius:14px; background:rgba(6,28,78,.42); backdrop-filter:blur(4px); box-shadow:0 6px 24px rgba(5,25,70,.25); }
.route { display:flex; align-items:center; justify-content:center; gap:12px; margin-top:16px; font-size:20px; }
.route .dash { flex:0 1 90px; border-top:3px dotted #ffd166; }
.card { background:rgba(255,255,255,.93); border-radius:20px; padding:26px 26px 22px;
  box-shadow:0 18px 50px rgba(5,25,70,.35); backdrop-filter:blur(6px); margin-bottom:22px; }
.card h2,.card h3 { margin:0 0 6px; font-size:22px; }
.card .sub { margin:0 0 18px; color:var(--muted); font-size:14.5px; line-height:1.5; }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.full { grid-column:1 / -1; }
label { display:block; font-size:13px; font-weight:700; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }
input { width:100%; margin-top:6px; padding:12px 14px; font-size:16px; color:var(--ink); border:1.5px solid #cfd9ea;
  border-radius:12px; background:#fff; outline:none; transition:.15s; }
input:focus { border-color:var(--brand); box-shadow:0 0 0 4px rgba(29,95,214,.18); }
.hint { display:block; font-size:12px; color:var(--muted); margin-top:4px; text-transform:none; font-weight:400; letter-spacing:0; }
.err { display:block; font-size:13px; color:var(--bad); margin-top:4px; text-transform:none; font-weight:600; letter-spacing:0; }
.alert { background:#fdecee; color:var(--bad); border-radius:12px; padding:10px 14px; margin:0 0 16px; font-size:14px; font-weight:600; }
.btn { display:inline-block; width:100%; margin-top:18px; padding:14px 18px; font-size:17px; font-weight:800; color:#fff;
  border:0; border-radius:14px; cursor:pointer; text-decoration:none; text-align:center;
  background:linear-gradient(135deg,var(--accent),var(--accent2)); box-shadow:0 8px 20px rgba(255,95,109,.4);
  transition:transform .12s, box-shadow .12s; }
.btn:hover { transform:translateY(-1px); box-shadow:0 12px 26px rgba(255,95,109,.5); }
.btn.ok { background:linear-gradient(135deg,#22b573,var(--ok)); box-shadow:0 8px 20px rgba(20,147,90,.4); }
.btn.no { background:#fff; color:var(--bad); border:2px solid var(--bad); box-shadow:none; }
.btnrow { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.fine { margin-top:14px; font-size:12.5px; color:var(--muted); line-height:1.5; }
.ticket { display:flex; border:2px dashed #b9c7e0; border-radius:16px; overflow:hidden; margin:14px 0 4px; background:#f5f9ff; text-align:left; }
.ticket .main { flex:1; padding:16px 18px; }
.ticket .stub { background:linear-gradient(160deg,var(--brand),#0a2e6e); color:#fff; padding:16px 18px; text-align:center; min-width:120px; }
.ticket .big { font-size:26px; font-weight:800; letter-spacing:1px; }
.ticket .small { font-size:12px; color:var(--muted); }
.ticket .stub .small { color:#cfe0ff; }
.price { font-size:30px; font-weight:800; }
.badge { display:inline-block; padding:4px 10px; border-radius:99px; font-size:12px; font-weight:700; background:#e6f6ee; color:var(--ok); }
.msg { text-align:center; }
.icon { width:68px; height:68px; border-radius:50%; margin:2px auto 14px; display:grid; place-items:center; }
.icon svg { width:34px; height:34px; }
.icon.good { background:#e3f6ec; color:var(--ok); box-shadow:0 0 0 8px #f1fbf6; }
.icon.info { background:#e4efff; color:var(--brand); box-shadow:0 0 0 8px #f1f6ff; }
.icon.warn { background:#fff1de; color:#d9822b; box-shadow:0 0 0 8px #fff8ee; }
.icon.off { background:#eceff4; color:#6b778a; box-shadow:0 0 0 8px #f6f7fa; }
.msg h3 { font-size:24px; }
.steps { list-style:none; margin:18px 0 2px; padding:0; text-align:left; }
.steps li { position:relative; padding:0 0 18px 44px; font-size:15px; }
.steps li:last-child { padding-bottom:0; }
.steps li span { display:block; color:var(--muted); font-size:13.5px; margin-top:2px; }
.steps li::before { content:""; position:absolute; left:6px; top:2px; width:20px; height:20px; border-radius:50%; border:2.5px solid #c3cfe4; background:#fff; }
.steps li::after { content:""; position:absolute; left:15px; top:26px; bottom:-2px; width:2px; background:#d5deee; }
.steps li:last-child::after { display:none; }
.steps li.done::before { background:var(--ok); border-color:var(--ok); }
.steps li.now::before { border-color:var(--accent); background:#fff3e8; box-shadow:0 0 0 5px rgba(255,138,61,.22); }
@media (max-width:520px) { .grid { grid-template-columns:1fr; } .ticket { flex-direction:column; } }
"""


def layout(inner: str) -> str:
    """A full page. `inner` is ready-made HTML (user text already escaped by the caller)."""
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Flight Price Watch</title><style>{STYLE}</style></head><body>"
        "<div class='sky' aria-hidden='true'>"
        "<svg class='path' viewBox='0 0 1000 240' fill='none'><path d='M0 200 C 250 -20, 600 20, 1000 150' "
        "stroke='#ffd166' stroke-width='4' stroke-dasharray='2 16' stroke-linecap='round'/></svg>"
        f"<svg class='plane-big' viewBox='0 0 24 24' fill='#fff'>{PLANE[PLANE.index('<path'):PLANE.rindex('</svg>')]}</svg></div>"
        "<main><header><div class='logo'>" + PLANE + "Flight Price Watch</div>"
        "<p>We check fares every day and email you the moment one fits your price range.</p>"
        "<div class='route'><span class='dash'></span><span>&#9992;</span><span class='dash'></span></div></header>"
        f"{inner}</main></body></html>")


def card(inner: str, extra: str = "") -> str:
    return f"<section class='card {extra}'>{inner}</section>"


def message(kind: str, title: str, text_html: str, button: tuple[str, str] | None = None) -> str:
    """A centered message card. `button` is (label, href). Title/text must already be escaped."""
    btn = f"<a class='btn' href='{button[1]}'>{button[0]}</a>" if button else ""
    return card(f"<div class='icon {kind}'>{ICONS[kind]}</div><h3>{title}</h3><p class='sub'>{text_html}</p>{btn}", "msg")
