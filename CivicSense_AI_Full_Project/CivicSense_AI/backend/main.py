"""
backend/main.py
------------------
CivicSense AI - FastAPI application entry point.

Run with:
    cd CivicSenseAI/backend
    uvicorn main:app --reload

Then open http://127.0.0.1:8000 in your browser.
"""

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.database import init_db
from backend.routes import router

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

app = FastAPI(title="CivicSense AI", description="Smarter Complaint Analysis for Better Governance.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    init_db()
    os.makedirs(UPLOAD_DIR, exist_ok=True)


# ---- API routes ----
app.include_router(router)

# ---- serve uploaded images ----
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# ---- serve frontend static assets (css/js) ----
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


# ---- serve frontend pages ----
@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/complaint.html")
async def serve_complaint():
    return FileResponse(os.path.join(FRONTEND_DIR, "complaint.html"))


@app.get("/tracking.html")
async def serve_tracking():
    return FileResponse(os.path.join(FRONTEND_DIR, "tracking.html"))


@app.get("/admin.html")
async def serve_admin():
    return FileResponse(os.path.join(FRONTEND_DIR, "admin.html"))
