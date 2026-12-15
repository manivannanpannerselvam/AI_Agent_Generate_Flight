"""
STEP 11, PART 1 - send one test email to Mailpit (a fake inbox on your computer)

First start Mailpit in another terminal:
    mailpit
Then run from the project root:
    uv run python step11_email_alert/send_test_email.py
Then open the inbox:
    http://localhost:8025
"""
import smtplib
from email.message import EmailMessage

# 1. write the email
email = EmailMessage()
email["From"] = "agent@flight.local"
email["To"] = "me@flight.local"
email["Subject"] = "Flight alert: SIN -> TRZ S$334"
email.set_content("Air India Express, direct, S$334. This is a test.")

# 2. send it to Mailpit (port 1025). Nothing leaves your computer.
try:
    with smtplib.SMTP("localhost", 1025, timeout=10) as server:
        server.send_message(email)
    print("Sent. Open http://localhost:8025")
except ConnectionRefusedError:
    print("Mailpit is not running. Start it in another terminal with: mailpit")
