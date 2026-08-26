"""
backend/routes.py
--------------------
All API endpoints for CivicSense AI.
"""

import os
import sys
import secrets
import shutil
from datetime import datetime, timezone

from fastapi import APIRouter, Form, File, UploadFile, HTTPException, Depends
from sqlalchemy import text

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import get_connection
from backend.models import AdminLogin, StatusUpdate, SendOTPRequest, VerifyOTPRequest
from backend import auth
from backend.services import otp_service, escalation_service
from AI.classifier import classify_complaint, get_department, compute_priority
from AI.sentiment import analyze_sentiment
from AI.duplicate import check_duplicate
from AI.fake_detector import detect_fake_complaint
from AI.resolution_predictor import predict_resolution

router = APIRouter()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Priority tiers, most urgent first - reused by every ORDER BY that ranks complaints.
_PRIORITY_ORDER_SQL = """
    CASE priority
        WHEN 'Critical' THEN 0
        WHEN 'High' THEN 1
        WHEN 'Medium' THEN 2
        WHEN 'Low' THEN 3
        ELSE 4
    END ASC
"""


def _row_to_dict(row):
    return dict(row._mapping)


def _generate_complaint_id():
    today = datetime.now().strftime("%Y%m%d")
    return f"CMP-{today}-{secrets.token_hex(3).upper()}"


# --------------------------------------------------------------------
# PUBLIC: list of the 10 civic departments (drives the login boxes and
# doesn't expose passwords - just key/label/description/icon).
# --------------------------------------------------------------------
@router.get("/api/departments")
async def list_departments():
    return [
        {"key": d["key"], "label": d["label"], "description": d["description"], "icon": d["icon"]}
        for d in auth.DEPARTMENTS
    ]


# --------------------------------------------------------------------
# CITIZEN: mobile OTP verification (Enhancement 1)
# --------------------------------------------------------------------
@router.post("/api/send-otp")
async def send_otp_route(payload: SendOTPRequest):
    result = otp_service.send_otp(payload.mobile)
    if not result["success"]:
        raise HTTPException(status_code=429, detail=result["message"])
    return result


@router.post("/api/verify-otp")
async def verify_otp_route(payload: VerifyOTPRequest):
    result = otp_service.verify_otp(payload.mobile, payload.otp)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.get("/api/verification-status")
async def verification_status(mobile: str):
    return {"mobile": mobile, "verified": otp_service.is_verified(mobile)}


# --------------------------------------------------------------------
# CITIZEN: submit a complaint
# --------------------------------------------------------------------
@router.post("/api/complaints")
async def submit_complaint(
    name: str = Form(...),
    phone: str = Form(...),
    location: str = Form(""),
    complaint: str = Form(...),
    latitude: float = Form(None),
    longitude: float = Form(None),
    image: UploadFile = File(None),
):
    # --- Enhancement 1: complaint form must stay locked until this number
    # has completed OTP verification ---
    if not otp_service.is_verified(phone):
        raise HTTPException(
            status_code=403,
            detail="Please verify your mobile number with OTP before submitting a complaint.",
        )

    # --- AI processing ---
    category = classify_complaint(complaint)
    sentiment = analyze_sentiment(complaint)
    department = get_department(category)
    priority = compute_priority(complaint, category, sentiment)

    # --- Enhancement 2: fake / spam complaint detection ---
    is_fake, fake_confidence = detect_fake_complaint(complaint)

    # --- Enhancement 3: expected resolution time prediction ---
    predicted_days, expected_resolution_date = predict_resolution(department, priority)

    with get_connection() as conn:
        # duplicate check against complaints in the same category
        rows = conn.execute(
            text("SELECT complaint_id, complaint FROM complaints WHERE category = :cat "
                 "ORDER BY id DESC LIMIT 200"),
            {"cat": category},
        ).mappings().all()
        existing = [dict(r) for r in rows]
        is_duplicate, duplicate_of, score = check_duplicate(complaint, existing)

        # --- save uploaded image, if any ---
        image_path = None
        if image is not None and image.filename:
            ext = os.path.splitext(image.filename)[1]
            safe_name = f"{secrets.token_hex(8)}{ext}"
            dest = os.path.join(UPLOAD_DIR, safe_name)
            with open(dest, "wb") as f:
                shutil.copyfileobj(image.file, f)
            image_path = f"/uploads/{safe_name}"

        complaint_id = _generate_complaint_id()
        now = datetime.now(timezone.utc).isoformat()

        conn.execute(
            text("""
                INSERT INTO complaints
                (complaint_id, name, phone, location, complaint, category, sentiment,
                 priority, department, status, latitude, longitude, image_path,
                 remarks, duplicate_of, created_at, updated_at,
                 fake_flag, fake_confidence, predicted_resolution_days,
                 expected_resolution_date, escalation_level, escalated_at)
                VALUES
                (:complaint_id, :name, :phone, :location, :complaint, :category, :sentiment,
                 :priority, :department, :status, :latitude, :longitude, :image_path,
                 :remarks, :duplicate_of, :created_at, :updated_at,
                 :fake_flag, :fake_confidence, :predicted_resolution_days,
                 :expected_resolution_date, :escalation_level, :escalated_at)
            """),
            {
                "complaint_id": complaint_id, "name": name, "phone": phone, "location": location,
                "complaint": complaint, "category": category, "sentiment": sentiment,
                "priority": priority, "department": department, "status": "Pending",
                "latitude": latitude, "longitude": longitude, "image_path": image_path,
                "remarks": None, "duplicate_of": duplicate_of, "created_at": now, "updated_at": now,
                "fake_flag": 1 if is_fake else 0, "fake_confidence": fake_confidence,
                "predicted_resolution_days": predicted_days,
                "expected_resolution_date": expected_resolution_date,
                "escalation_level": "None", "escalated_at": None,
            },
        )
        conn.commit()

    return {
        "complaint_id": complaint_id,
        "category": category,
        "sentiment": sentiment,
        "priority": priority,
        "department": department,
        "status": "Pending",
        "is_possible_duplicate": is_duplicate,
        "duplicate_of": duplicate_of,
        "similarity_score": score,
        "is_fake": is_fake,
        "fake_confidence": fake_confidence,
        "predicted_resolution_days": predicted_days,
        "expected_resolution_date": expected_resolution_date,
        "message": "Complaint submitted successfully. Save your Complaint ID to track its status.",
    }


# --------------------------------------------------------------------
# CITIZEN: track a complaint
# --------------------------------------------------------------------
@router.get("/api/track/{complaint_id}")
async def track_complaint(complaint_id: str):
    with get_connection() as conn:
        row = conn.execute(
            text("SELECT * FROM complaints WHERE complaint_id = :cid"),
            {"cid": complaint_id},
        ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="No complaint found with that ID")
    return dict(row)


# --------------------------------------------------------------------
# ADMIN: login / logout
# --------------------------------------------------------------------
@router.post("/api/admin/login")
async def admin_login(payload: AdminLogin):
    session = auth.login(payload.username, payload.password)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return session


@router.post("/api/admin/logout")
async def admin_logout(admin: dict = Depends(auth.require_admin)):
    auth.logout(admin["token"])
    return {"message": "Logged out"}


# --------------------------------------------------------------------
# ADMIN: list all complaints (protected, department-scoped)
# --------------------------------------------------------------------
@router.get("/api/admin/complaints")
async def list_complaints(admin: dict = Depends(auth.require_admin)):
    escalation_service.recompute_escalations()  # Enhancement 4: keep escalation_level fresh
    dept = admin["department"]
    with get_connection() as conn:
        if dept == "ALL":
            rows = conn.execute(
                text(f"SELECT * FROM complaints ORDER BY {_PRIORITY_ORDER_SQL}, id DESC")
            ).mappings().all()
        else:
            rows = conn.execute(
                text(f"SELECT * FROM complaints WHERE department = :dept "
                     f"ORDER BY {_PRIORITY_ORDER_SQL}, id DESC"),
                {"dept": dept},
            ).mappings().all()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------
# ADMIN: update complaint status (protected, department-scoped)
# --------------------------------------------------------------------
@router.put("/api/admin/complaints/{complaint_id}/status")
async def update_status(complaint_id: str, payload: StatusUpdate, admin: dict = Depends(auth.require_admin)):
    if payload.status not in ("Pending", "Assigned", "Resolved"):
        raise HTTPException(status_code=400, detail="status must be Pending, Assigned or Resolved")

    with get_connection() as conn:
        row = conn.execute(
            text("SELECT department FROM complaints WHERE complaint_id = :cid"),
            {"cid": complaint_id},
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if admin["department"] != "ALL" and row["department"] != admin["department"]:
            raise HTTPException(status_code=403, detail="This complaint belongs to a different department")

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            text("UPDATE complaints SET status = :status, remarks = :remarks, updated_at = :now "
                 "WHERE complaint_id = :cid"),
            {"status": payload.status, "remarks": payload.remarks, "now": now, "cid": complaint_id},
        )
        conn.commit()
    return {"message": "Status updated"}


# --------------------------------------------------------------------
# ADMIN: dashboard aggregate stats (protected, department-scoped)
# --------------------------------------------------------------------
@router.get("/api/admin/stats")
async def admin_stats(admin: dict = Depends(auth.require_admin)):
    escalation_service.recompute_escalations()  # Enhancement 4: keep escalation_level fresh
    dept = admin["department"]
    scoped = dept != "ALL"
    params = {"dept": dept} if scoped else {}
    where = "WHERE department = :dept" if scoped else ""
    where_and = "AND department = :dept" if scoped else ""

    with get_connection() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) AS c FROM complaints {where}"), params).mappings().first()["c"]
        pending = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE status = 'Pending' {where_and}"), params
        ).mappings().first()["c"]
        resolved = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE status = 'Resolved' {where_and}"), params
        ).mappings().first()["c"]
        critical = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE priority = 'Critical' {where_and}"), params
        ).mappings().first()["c"]

        by_category = {
            r["category"]: r["c"] for r in conn.execute(
                text(f"SELECT category, COUNT(*) AS c FROM complaints {where} GROUP BY category"), params
            ).mappings().all()
        }
        by_department = {
            r["department"]: r["c"] for r in conn.execute(
                text(f"SELECT department, COUNT(*) AS c FROM complaints {where} GROUP BY department"), params
            ).mappings().all()
        }
        by_day = {
            r["day"]: r["c"] for r in conn.execute(
                text(f"SELECT substr(created_at,1,10) AS day, COUNT(*) AS c FROM complaints "
                     f"{where} GROUP BY day ORDER BY day"), params
            ).mappings().all()
        }

        # ---- Enhancement 5: Smart Analytics (extra dashboard cards/charts) ----
        verified_citizens = conn.execute(
            text("SELECT COUNT(*) AS c FROM verified_users WHERE otp_verified = 1")
        ).mappings().first()["c"]
        fake_complaints = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE fake_flag = 1 {where_and}"), params
        ).mappings().first()["c"]
        escalated_complaints = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE escalation_level IS NOT NULL "
                 f"AND escalation_level != 'None' {where_and}"), params
        ).mappings().first()["c"]
        critical_escalations = conn.execute(
            text(f"SELECT COUNT(*) AS c FROM complaints WHERE escalation_level = 'Commissioner' {where_and}"), params
        ).mappings().first()["c"]
        avg_resolution_row = conn.execute(
            text(f"SELECT AVG(predicted_resolution_days) AS avg_days FROM complaints "
                 f"WHERE predicted_resolution_days IS NOT NULL {where_and}"), params
        ).mappings().first()
        avg_resolution_days = round(avg_resolution_row["avg_days"], 1) if avg_resolution_row["avg_days"] is not None else 0

        verification_trend = {
            r["day"]: r["c"] for r in conn.execute(
                text("SELECT substr(verified_at,1,10) AS day, COUNT(*) AS c FROM verified_users "
                     "WHERE otp_verified = 1 GROUP BY day ORDER BY day")
            ).mappings().all()
        }

    return {
        "total": total,
        "pending": pending,
        "resolved": resolved,
        "critical": critical,
        "by_category": by_category,
        "by_department": by_department,
        "by_day": by_day,
        "verified_citizens": verified_citizens,
        "fake_complaints": fake_complaints,
        "escalated_complaints": escalated_complaints,
        "critical_escalations": critical_escalations,
        "avg_resolution_days": avg_resolution_days,
        "verification_trend": verification_trend,
    }


# --------------------------------------------------------------------
# ADMIN: Citizen Trust Score / department performance (Enhancement 6)
# --------------------------------------------------------------------
@router.get("/api/analytics/trust-score")
async def trust_score_analytics(admin: dict = Depends(auth.require_admin)):
    dept = admin["department"]
    where = "WHERE department = :dept" if dept != "ALL" else ""
    params = {"dept": dept} if dept != "ALL" else {}

    with get_connection() as conn:
        rows = conn.execute(
            text(f"SELECT department, status, created_at, updated_at FROM complaints {where}"), params
        ).mappings().all()

    stats = {}
    for r in rows:
        d = r["department"] or "Unassigned"
        entry = stats.setdefault(d, {"total": 0, "resolved": 0, "resolution_days": []})
        entry["total"] += 1
        if r["status"] == "Resolved":
            entry["resolved"] += 1
            try:
                created = datetime.fromisoformat(r["created_at"])
                updated = datetime.fromisoformat(r["updated_at"])
                entry["resolution_days"].append((updated - created).total_seconds() / 86400)
            except Exception:
                pass

    result = []
    for d, s in stats.items():
        trust_score = round((s["resolved"] / s["total"]) * 100, 1) if s["total"] else 0.0
        avg_days = round(sum(s["resolution_days"]) / len(s["resolution_days"]), 1) if s["resolution_days"] else None
        result.append({
            "department": d,
            "total_complaints": s["total"],
            "resolved_complaints": s["resolved"],
            "trust_score": trust_score,
            "avg_resolution_days": avg_days,
        })
    result.sort(key=lambda x: x["trust_score"], reverse=True)
    return result


# --------------------------------------------------------------------
# ADMIN: Escalation analytics (Enhancement 4/5)
# --------------------------------------------------------------------
@router.get("/api/analytics/escalations")
async def escalation_analytics(admin: dict = Depends(auth.require_admin)):
    escalation_service.recompute_escalations()
    dept = admin["department"]
    where = "WHERE escalation_level IS NOT NULL AND escalation_level != 'None'"
    params = {}
    if dept != "ALL":
        where += " AND department = :dept"
        params["dept"] = dept

    with get_connection() as conn:
        rows = conn.execute(
            text(f"SELECT complaint_id, department, priority, status, escalation_level, "
                 f"escalated_at, created_at FROM complaints {where} ORDER BY escalated_at DESC"),
            params,
        ).mappings().all()

    by_level = {"Officer": 0, "Regional Officer": 0, "Commissioner": 0}
    by_day = {}
    for r in rows:
        if r["escalation_level"] in by_level:
            by_level[r["escalation_level"]] += 1
        if r["escalated_at"]:
            day = r["escalated_at"][:10]
            by_day[day] = by_day.get(day, 0) + 1

    return {
        "total_escalated": len(rows),
        "critical_escalations": by_level.get("Commissioner", 0),
        "by_level": by_level,
        "by_day": dict(sorted(by_day.items())),
        "complaints": [dict(r) for r in rows],
    }


# --------------------------------------------------------------------
# ADMIN: Fake / spam complaint analytics (Enhancement 2/5)
# --------------------------------------------------------------------
@router.get("/api/analytics/fake-complaints")
async def fake_complaints_analytics(admin: dict = Depends(auth.require_admin)):
    dept = admin["department"]
    where = "WHERE fake_flag = 1"
    params = {}
    if dept != "ALL":
        where += " AND department = :dept"
        params["dept"] = dept

    with get_connection() as conn:
        rows = conn.execute(
            text(f"SELECT complaint_id, name, phone, complaint, department, fake_confidence, "
                 f"created_at FROM complaints {where} ORDER BY id DESC"),
            params,
        ).mappings().all()

    by_day = {}
    for r in rows:
        day = (r["created_at"] or "")[:10]
        by_day[day] = by_day.get(day, 0) + 1

    return {
        "total_fake": len(rows),
        "by_day": dict(sorted(by_day.items())),
        "complaints": [dict(r) for r in rows],
    }


# --------------------------------------------------------------------
# ADMIN: map data (protected, department-scoped)
# --------------------------------------------------------------------
@router.get("/api/admin/map")
async def admin_map(admin: dict = Depends(auth.require_admin)):
    dept = admin["department"]
    with get_connection() as conn:
        if dept == "ALL":
            rows = conn.execute(
                text("SELECT complaint_id, category, priority, status, latitude, longitude, location "
                     "FROM complaints WHERE latitude IS NOT NULL AND longitude IS NOT NULL")
            ).mappings().all()
        else:
            rows = conn.execute(
                text("SELECT complaint_id, category, priority, status, latitude, longitude, location "
                     "FROM complaints WHERE latitude IS NOT NULL AND longitude IS NOT NULL "
                     "AND department = :dept"),
                {"dept": dept},
            ).mappings().all()
    return [dict(r) for r in rows]
