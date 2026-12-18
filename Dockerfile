# One image for the web site AND the daily job (they use the same code)
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 TZ=Asia/Singapore
WORKDIR /app

# dependencies first, so rebuilding after a code change is fast
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY step09_real_data ./step09_real_data
COPY step11_email_alert ./step11_email_alert
COPY step12_approve_from_email ./step12_approve_from_email
COPY step14_price_watch ./step14_price_watch
COPY step15_daily_scheduler ./step15_daily_scheduler
COPY step16_public_watches ./step16_public_watches
COPY step17_explain_deal ./step17_explain_deal

ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
CMD ["uvicorn", "watch_site:app", "--app-dir", "step16_public_watches", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
