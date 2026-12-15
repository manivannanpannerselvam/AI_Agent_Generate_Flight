"""
Send one REAL test email through Gmail, to yourself.

Add to ./.env first:
    GMAIL_ADDRESS=your_address@gmail.com
    GMAIL_APP_PASSWORD=your16charpassword

Run from the project root:
    uv run python step11_email_alert/send_gmail_test.py
"""
import os
import smtplib
import sys
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()
address = os.getenv("GMAIL_ADDRESS")
password = os.getenv("GMAIL_APP_PASSWORD")
if not address or not password:
    sys.exit("Add GMAIL_ADDRESS and GMAIL_APP_PASSWORD to the .env file first.")

email = EmailMessage()
email["From"] = address
email["To"] = address                       # send only to yourself while testing
email["Subject"] = "Flight agent: Gmail test"
email.set_content("If you can read this, Gmail sending works.")

# Gmail: port 465, encrypted, needs login (Mailpit needed neither)
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(address, password)
        server.send_message(email)
    print("Sent. Check your Gmail inbox (and Spam).")
except smtplib.SMTPAuthenticationError:
    print("Login failed. Use an App Password, not your normal Gmail password.")
