# Project Brief: Flight Price Tracker & Booking Agent

## 1. What we are building

An AI agent web app that **tracks flight prices every day** for a route and date chosen by the user. When the price falls inside the user's price range, it **emails the user**, and **books the ticket only after the user approves** (human-in-the-loop).

Example: "Watch Singapore (SIN) → Chennai (MAA) on 15 June 2027, direct flights only, price between $100 and $200. Email me when a flight is in that range, and book only after I approve."

This is a learning and portfolio project for becoming an AI engineer. It must be built **step by step, phase by phase**, with clear explanations of the code.

## 2. Users

- **Admin (me):** invites users, sets limits, approves bookings, sees all activity.
- **Invited users (friends):** create price watches, approve alerts, enter passenger details, pay and book for themselves.
- **No public access.** Only invited, logged-in users can use the app.

## 3. Main user flow

1. User logs in (invite-only allowlist).
2. User creates a **price watch**: origin, destination, departure date, passengers, direct only (yes/no), min price, max price.
3. A **daily scheduled job** searches flights for every active watch.
4. Prices are saved in a **price history** table.
5. If a flight is within the user's price range, the agent **sends an email** with flight details and a secure **"Review & Book"** link.
6. The agent **pauses** (LangGraph `interrupt`) and waits for the user. This may take hours or days.
7. User opens the link, reviews the flight, enters **passenger details** (name exactly as in passport, date of birth, gender, passport number, expiry, nationality, email, phone).
8. The agent **rechecks the price and availability** (offers expire quickly).
9. User sees a **final summary** (flight, date, passenger names, total price, refund rules) and **confirms** (second `interrupt`).
10. User **pays** on a hosted payment page (Duffel Payments or Stripe).
11. (Optional) **Admin approval** before booking (third `interrupt`).
12. The agent **books the ticket** through the Duffel API and **emails the confirmation** with the booking reference.

If the price is not in range, the agent saves the price and tries again the next day.

## 4. LangGraph agent design

Graph nodes:

```
daily_trigger
  → search_flights
  → filter_and_rank        (price range, direct only, cheapest first)
  → save_price_history
  → check_in_range ── no → END (try again tomorrow)
        yes
  → send_alert_email
  → wait_for_user_approval     (interrupt #1)
  → collect_passenger_details
  → recheck_price              (if price went up → ask user again)
  → confirm_summary            (interrupt #2)
  → payment
  → admin_approval             (interrupt #3, optional)
  → book_flight
  → send_confirmation_email
  → END
```

- Use a **persistent checkpointer** (`SqliteSaver` in development, `PostgresSaver` in production), not `MemorySaver`, because the graph waits for days.
- **One `thread_id` per price watch.**
- Resume the graph with `Command(resume=...)` from FastAPI endpoints when the user clicks links or submits forms.
- The LLM is **optional**: use it only to parse plain-English requests into structured fields and to write a friendly email summary. Price checks, limits and booking are plain Python logic.

## 5. Tech stack

| Part | Tool |
|---|---|
| Agent workflow | LangGraph |
| Backend API | FastAPI |
| Flight search + booking | Duffel API (test mode first, live later) |
| Database | SQLite (dev) → PostgreSQL (prod) |
| Daily scheduler | APScheduler (dev) → AWS EventBridge / cron (prod) |
| Email | Mailpit (dev/testing) → AWS SES or Gmail SMTP |
| Login | Simple email allowlist first → Clerk / Auth0 / AWS Cognito later |
| Payments | Duffel Payments or Stripe Checkout (hosted page only) |
| LLM (optional) | Claude or OpenAI API, or Ollama locally |
| Frontend | Simple FastAPI + Jinja templates or Streamlit first → React/Next.js later |
| Testing | pytest, respx, freezegun, Playwright, Mailpit |
| CI/CD | GitHub Actions |
| Hosting | AWS (App Runner / ECS / Lambda) or Render |

## 6. Data model (starting point)

- **users**: id, email, role (admin/user), status (pending/approved/blocked), max_price, max_bookings_per_month
- **price_watches**: id, user_id, origin, destination, departure_date, passengers, direct_only, min_price, max_price, status (active/paused/booked/cancelled), thread_id
- **price_history**: id, watch_id, checked_at, airline, flight_number, stops, price, currency, offer_id
- **bookings**: id, watch_id, user_id, duffel_order_id, booking_reference, total_amount, status, created_at
- **approval_tokens**: id, watch_id, token_hash, purpose, expires_at, used_at

Passport details are **not stored long-term**. They are sent to Duffel at booking time and then deleted, or encrypted if they must be kept temporarily.

## 7. Restrictions and safety rules (must follow)

1. **Invite-only:** only emails on the allowlist (or approved by the admin) can log in.
2. **Per-user limits:** max ticket price, max bookings per month, max active watches, max passengers.
3. **Never book without explicit human confirmation.** Rejecting or ignoring must never create a booking.
4. **Recheck the price before booking.** If it changed, ask the user again.
5. **Payment before booking.** Never use card numbers directly; only hosted payment pages.
6. **No double bookings:** approval links work only once (idempotency).
7. **Secure links:** signed tokens that expire (e.g. 24 hours).
8. **Kill switch:** `BOOKING_ENABLED=false` stops all bookings immediately.
9. **Admin alerts:** email the admin on every new user, booking and failed payment.
10. **Rate limits:** limit searches per user per day.
11. **Secrets in `.env` only**, never committed. Use the `duffel_test_` token during development. Tests and CI must fail if a `duffel_live_` token is used.
12. **Logging:** log every search, approval, payment and booking for traceability.

## 8. Testing strategy

- **Unit tests (pytest):** price-range logic, filters, limits.
- **Mocked Duffel (respx):** fixtures saved from real test-mode responses.
- **Agent tests:** graph pauses at each interrupt and resumes correctly; "reject never books"; "price increased asks again"; "offer expired" and API error handling.
- **API tests (FastAPI TestClient):** non-invited user gets 403; link works only once; expired link rejected.
- **Email tests:** Mailpit in Docker.
- **Time tests (freezegun):** daily schedule and link expiry.
- **Integration tests:** real Duffel **test mode**, marked `integration`.
- **E2E (Playwright):** login → create watch → trigger check → open email link → passenger form → confirm → booked page.
- **LLM evals (if LLM is used):** 20–30 sample requests with expected structured output.
- **CI (GitHub Actions):** fast tests on every push; integration tests on main only.

## 9. Build phases

Build one phase at a time. Finish, test and explain each phase before starting the next.

1. **Project setup:** folder structure, virtual environment, requirements, `.env.example`, README.
2. **Mock flight provider + price history:** fake flights, SQLite storage, price-range logic, unit tests.
3. **First LangGraph graph:** search → filter → save → check_in_range, with tests.
4. **Email alert:** send alert email to Mailpit.
5. **Human-in-the-loop:** interrupt after the email, persistent checkpointer, FastAPI approve/reject endpoints with signed one-time tokens.
6. **Passenger details + recheck + confirmation:** form, price recheck, second interrupt.
7. **Duffel test mode:** replace the mock with the real Duffel API (search + create order).
8. **Daily scheduler:** run all active watches every day.
9. **Users and restrictions:** login, allowlist, roles, limits, kill switch, admin page.
10. **Payments:** hosted payment page (test mode), admin approval interrupt.
11. **Testing and CI:** Playwright E2E, Mailpit, GitHub Actions.
12. **Deployment:** Docker + AWS (or Render), PostgreSQL, SES.
13. **Go live (later, optional):** Duffel live token, real payments, privacy notice, encryption review, licensing check.

## 10. Out of scope (for now)

- Round trips and multi-city trips (one-way first)
- Seat selection, extra baggage, loyalty programmes
- Hotels and cars
- Mobile app
- Public sign-up without admin approval

## 11. Instructions for Claude Code

- Work **one phase at a time**. Do not jump ahead.
- Before writing code for a phase, briefly explain the plan.
- Keep code **simple and readable**; this is a learning project. Explain new LangGraph or FastAPI concepts as you use them.
- Write **tests for every phase** and run them before saying the phase is done.
- Use **Duffel test mode only** unless I explicitly say to go live.
- Never hard-code secrets; use `.env`.
- After each phase, give a short summary: what was built, how to run it, how to test it, and what comes next.
