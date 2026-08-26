"""
backend/models.py
-------------------
Pydantic schemas used by the FastAPI routes.
"""

from pydantic import BaseModel
from typing import Optional


class AdminLogin(BaseModel):
    username: str
    password: str


class StatusUpdate(BaseModel):
    status: str  # "Pending" | "Assigned" | "Resolved"
    remarks: Optional[str] = None


class SendOTPRequest(BaseModel):
    mobile: str


class VerifyOTPRequest(BaseModel):
    mobile: str
    otp: str


class ComplaintOut(BaseModel):
    complaint_id: str
    name: str
    phone: str
    location: Optional[str]
    complaint: str
    category: Optional[str]
    sentiment: Optional[str]
    priority: Optional[str]
    department: Optional[str]
    status: str
    latitude: Optional[float]
    longitude: Optional[float]
    image_path: Optional[str]
    remarks: Optional[str]
    duplicate_of: Optional[str]
    created_at: str
    updated_at: str
