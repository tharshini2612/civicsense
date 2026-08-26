"""
backend/auth.py
------------------
Admin authentication - one super-admin account with full visibility, plus
one dedicated login for each of the 10 civic departments below. A
department account only ever sees complaints whose `department` field
matches its own department label, giving full data isolation between
departments.

Credentials (demo / hackathon - swap in hashed passwords + a real user
store before any production launch):

    Super Admin        admin              / 123
    Roads               roads_admin        / roads@123
    Water                water_admin        / water@123
    Sanitation           sanitation_admin   / sanitation@123
    Electricity           electricity_admin  / electricity@123
    Environment            environment_admin  / environment@123
    Transport               transport_admin    / transport@123
    Public Health             public_health_admin / publichealth@123
    Government Services         gov_services_admin  / govservices@123
    Corruption                     corruption_admin    / corruption@123
    Public Safety                     public_safety_admin / publicsafety@123

Sessions are simple random bearer tokens kept in memory (they reset on
every server restart, same as before - only complaint DATA is now made
durable via backend/database.py).
"""

import secrets
from fastapi import Header, HTTPException

# --------------------------------------------------------------------
# The 10 civic departments. `key` drives the login username & password,
# `label` is the exact string stored in complaints.department and shown
# throughout the UI, `description` is shown on each department's login
# card and mirrors what was requested.
# --------------------------------------------------------------------
DEPARTMENTS = [
    {"key": "roads", "label": "Roads", "icon": "🛣️",
     "description": "Potholes, damaged roads, missing signs, road markings"},
    {"key": "water", "label": "Water", "icon": "💧",
     "description": "Leakage, low pressure, contaminated water, no supply"},
    {"key": "sanitation", "label": "Sanitation", "icon": "🗑️",
     "description": "Garbage overflow, missed collection, open dumping"},
    {"key": "electricity", "label": "Electricity", "icon": "⚡",
     "description": "Power outage, damaged poles, exposed wires"},
    {"key": "environment", "label": "Environment", "icon": "🌳",
     "description": "Air pollution, illegal waste burning, noise pollution"},
    {"key": "transport", "label": "Transport", "icon": "🚌",
     "description": "Bus delays, broken bus shelters, illegal parking"},
    {"key": "public_health", "label": "Public Health", "icon": "🏥",
     "description": "Mosquito breeding, stagnant water, unhygienic markets"},
    {"key": "gov_services", "label": "Government Services", "icon": "📄",
     "description": "Certificate delays, pension issues, document verification"},
    {"key": "corruption", "label": "Corruption", "icon": "⚖️",
     "description": "Bribery, misuse of public funds, misconduct"},
    {"key": "public_safety", "label": "Public Safety", "icon": "🚨",
     "description": "Broken streetlights, abandoned vehicles, unsafe public spaces"},
]

PASSWORD_SUFFIX = {
    "roads": "roads@123",
    "water": "water@123",
    "sanitation": "sanitation@123",
    "electricity": "electricity@123",
    "environment": "environment@123",
    "transport": "transport@123",
    "public_health": "publichealth@123",
    "gov_services": "govservices@123",
    "corruption": "corruption@123",
    "public_safety": "publicsafety@123",
}

ADMIN_ACCOUNTS = {
    "admin": {"password": "123", "department": "ALL", "label": "Super Admin", "icon": "🛡️"},
}
for _d in DEPARTMENTS:
    ADMIN_ACCOUNTS[f"{_d['key']}_admin"] = {
        "password": PASSWORD_SUFFIX[_d["key"]],
        "department": _d["label"],
        "label": _d["label"],
        "icon": _d["icon"],
    }

# in-memory session store: token -> account info dict
_active_tokens = {}


def login(username: str, password: str):
    """Returns the session dict on success, or None on bad credentials."""
    account = ADMIN_ACCOUNTS.get(username)
    if account and secrets.compare_digest(account["password"], password):
        token = secrets.token_hex(16)
        session = {
            "token": token,
            "username": username,
            "department": account["department"],
            "label": account["label"],
            "icon": account["icon"],
        }
        _active_tokens[token] = session
        return session
    return None


def logout(token: str):
    _active_tokens.pop(token, None)


def require_admin(authorization: str = Header(default=None)):
    """
    FastAPI dependency - raises 401 if the bearer token is missing/invalid,
    otherwise returns the logged-in account's session dict (including which
    department it is scoped to) for the route to use.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing admin token")
    token = authorization.split(" ", 1)[1]
    session = _active_tokens.get(token)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired admin session")
    return session
