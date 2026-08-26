"""
backend/services/otp_service.py
----------------------------------
Mobile OTP verification service, built with a provider abstraction so a
real SMS gateway can be dropped in later without touching any calling
code.

DEV MODE (default, no API keys needed):
  OTPs are generated, kept in memory, and printed to the server console
  instead of being sent through a paid SMS gateway. The API response also
  echoes the OTP back in a `dev_otp` field so the frontend can display it
  during a hackathon demo. This keeps the whole flow fully working with
  zero external dependencies or cost.

PRODUCTION:
  Set the OTP_PROVIDER environment variable to "msg91" or "twilio" and
  fill in the corresponding _send_via_* function below with your API
  key(s). If the real provider isn't fully configured yet, sending
  automatically falls back to dev mode so the app never crashes.

Verified status is persisted in the `verified_users` table (see
backend/database.py) so it survives across requests/sessions.
"""

import os
import random
import time
from datetime import datetime, timezone

from sqlalchemy import text

from backend.database import get_connection

OTP_LENGTH = 6
OTP_EXPIRY_SECONDS = 5 * 60        # 5 minutes
RESEND_COOLDOWN_SECONDS = 30       # 30 seconds
MAX_ATTEMPTS = 5

# "dev" (default) | "msg91" | "twilio"
OTP_PROVIDER = os.environ.get("OTP_PROVIDER", "dev").lower()

# In-memory pending-OTP store: { mobile: {"otp", "expires_at", "sent_at", "attempts"} }
# A hackathon-friendly choice - swap for Redis/DB-backed storage if you need
# OTPs to survive a server restart.
_otp_store = {}


def _generate_otp() -> str:
    return "".join(random.choices("0123456789", k=OTP_LENGTH))


def _send_via_dev(mobile: str, otp: str):
    """Development fallback - no paid SMS API needed. Logs to console."""
    print(f"[otp_service] DEV MODE — OTP for {mobile} is: {otp} (valid {OTP_EXPIRY_SECONDS // 60} min)")


def _send_via_msg91(mobile: str, otp: str):
    """
    Plug in MSG91 here for production use.

    Example (uncomment and fill in once you have an MSG91 account):

        import requests
        MSG91_AUTH_KEY = os.environ["MSG91_AUTH_KEY"]
        MSG91_TEMPLATE_ID = os.environ["MSG91_TEMPLATE_ID"]
        requests.post(
            "https://control.msg91.com/api/v5/otp",
            params={"template_id": MSG91_TEMPLATE_ID, "mobile": mobile, "otp": otp},
            headers={"authkey": MSG91_AUTH_KEY},
            timeout=10,
        ).raise_for_status()
    """
    raise NotImplementedError("MSG91 not configured - set MSG91_AUTH_KEY/MSG91_TEMPLATE_ID and implement this function.")


def _send_via_twilio(mobile: str, otp: str):
    """
    Plug in Twilio here for production use.

    Example (uncomment and fill in once you have a Twilio account):

        from twilio.rest import Client
        TWILIO_SID = os.environ["TWILIO_ACCOUNT_SID"]
        TWILIO_AUTH_TOKEN = os.environ["TWILIO_AUTH_TOKEN"]
        TWILIO_FROM_NUMBER = os.environ["TWILIO_FROM_NUMBER"]
        client = Client(TWILIO_SID, TWILIO_AUTH_TOKEN)
        client.messages.create(
            body=f"Your CivicSense AI OTP is {otp}. It expires in 5 minutes.",
            from_=TWILIO_FROM_NUMBER,
            to=mobile,
        )
    """
    raise NotImplementedError("Twilio not configured - set TWILIO_* env vars and implement this function.")


def send_otp(mobile: str) -> dict:
    """
    Generates and "sends" a 6-digit OTP for the given mobile number.
    Returns {"success", "message", "resend_in", "dev_otp"}.
    """
    mobile = (mobile or "").strip()
    if not mobile:
        return {"success": False, "message": "Mobile number is required.", "resend_in": 0}

    now = time.time()
    existing = _otp_store.get(mobile)
    if existing and (now - existing["sent_at"]) < RESEND_COOLDOWN_SECONDS:
        wait = int(RESEND_COOLDOWN_SECONDS - (now - existing["sent_at"]))
        return {"success": False, "message": f"Please wait {wait}s before requesting another OTP.", "resend_in": wait}

    otp = _generate_otp()
    _otp_store[mobile] = {"otp": otp, "expires_at": now + OTP_EXPIRY_SECONDS, "sent_at": now, "attempts": 0}

    try:
        if OTP_PROVIDER == "msg91":
            _send_via_msg91(mobile, otp)
        elif OTP_PROVIDER == "twilio":
            _send_via_twilio(mobile, otp)
        else:
            _send_via_dev(mobile, otp)
    except NotImplementedError as e:
        # Never let a half-configured provider break the demo - fall back.
        print(f"[otp_service] {e} Falling back to dev mode.")
        _send_via_dev(mobile, otp)

    return {
        "success": True,
        "message": "OTP sent successfully.",
        "resend_in": RESEND_COOLDOWN_SECONDS,
        # Only ever populated in dev mode, so the OTP flow can be demoed
        # without a real phone / paid SMS gateway. Remove/guard this in
        # a real production deployment.
        "dev_otp": otp if OTP_PROVIDER == "dev" else None,
    }


def verify_otp(mobile: str, otp: str) -> dict:
    """
    Verifies the OTP for a mobile number. On success, marks the number as
    verified in the `verified_users` table.
    Returns {"success", "message"}.
    """
    mobile = (mobile or "").strip()
    otp = (otp or "").strip()
    record = _otp_store.get(mobile)

    if not record:
        return {"success": False, "message": "No OTP was requested for this number. Please request one first."}

    now = time.time()
    if now > record["expires_at"]:
        _otp_store.pop(mobile, None)
        return {"success": False, "message": "OTP has expired. Please request a new one."}

    record["attempts"] += 1
    if record["attempts"] > MAX_ATTEMPTS:
        _otp_store.pop(mobile, None)
        return {"success": False, "message": "Too many incorrect attempts. Please request a new OTP."}

    if record["otp"] != otp:
        return {"success": False, "message": "Incorrect OTP. Please try again."}

    _otp_store.pop(mobile, None)
    now_iso = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        row = conn.execute(
            text("SELECT id FROM verified_users WHERE mobile = :mobile"), {"mobile": mobile}
        ).mappings().first()
        if row:
            conn.execute(
                text("UPDATE verified_users SET otp_verified = 1, verified_at = :now WHERE mobile = :mobile"),
                {"now": now_iso, "mobile": mobile},
            )
        else:
            conn.execute(
                text("INSERT INTO verified_users (mobile, otp_verified, verified_at) VALUES (:mobile, 1, :now)"),
                {"mobile": mobile, "now": now_iso},
            )
        conn.commit()

    return {"success": True, "message": "Mobile number verified successfully."}


def is_verified(mobile: str) -> bool:
    """Checks the database for a mobile number's verification status."""
    mobile = (mobile or "").strip()
    if not mobile:
        return False
    with get_connection() as conn:
        row = conn.execute(
            text("SELECT otp_verified FROM verified_users WHERE mobile = :mobile"), {"mobile": mobile}
        ).mappings().first()
    return bool(row and row["otp_verified"])
