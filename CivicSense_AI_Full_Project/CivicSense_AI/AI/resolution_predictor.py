"""
AI/resolution_predictor.py
------------------------------
Predicts an expected resolution window for a complaint, based on
department-level SLA norms and adjusted by AI-assigned priority.

Typical turnaround (department -> (min, max) days), matching the examples
in the brief (Garbage/Sanitation -> 2-3 days, Roads -> 5-7 days,
Public Safety streetlights -> 1-2 days, Water -> 3-5 days, etc).
"""

from datetime import datetime, timedelta, timezone

DEPARTMENT_RESOLUTION_DAYS = {
    "Roads": (5, 7),
    "Water": (3, 5),
    "Sanitation": (2, 3),
    "Electricity": (1, 2),
    "Environment": (4, 6),
    "Transport": (3, 5),
    "Public Health": (3, 5),
    "Government Services": (5, 10),
    "Corruption": (7, 14),
    "Public Safety": (1, 2),
}

DEFAULT_RANGE = (3, 5)

# Higher-priority complaints get an expedited turnaround estimate.
PRIORITY_MULTIPLIER = {"Critical": 0.4, "High": 0.7, "Medium": 1.0, "Low": 1.3}


def predict_resolution(department: str, priority: str = "Medium"):
    """
    Returns (predicted_days: int, expected_resolution_date: str "YYYY-MM-DD").
    `predicted_days` is the priority-adjusted upper bound of the
    department's typical SLA window - the single headline number shown to
    citizens and admins.
    """
    low, high = DEPARTMENT_RESOLUTION_DAYS.get(department, DEFAULT_RANGE)
    multiplier = PRIORITY_MULTIPLIER.get(priority, 1.0)
    predicted_days = max(1, round(high * multiplier))

    expected_date = (datetime.now(timezone.utc) + timedelta(days=predicted_days)).date().isoformat()
    return predicted_days, expected_date
