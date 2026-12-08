"""Run locally with python app.py. API routes and the web interface share one origin."""
import argparse
import getpass
import hashlib
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import date
from typing import Literal

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

import db

COOKIE = "campusfolio_session"
SESSION_TTL = 8 * 3600


@asynccontextmanager
async def lifespan(_):
    accounts = db.initialize()
    if accounts:
        print("\nFirst-run local accounts. Save the passwords for the accounts you want to use.", flush=True)
        for username, role, password in accounts:
            print(f"  {role:7}  {username:8}  {password}", flush=True)
        print("Use the reset-password command in README.md if needed.\n", flush=True)
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.mount("/static", StaticFiles(directory=db.ROOT / "static"), name="static")


@app.middleware("http")
async def local_requests(request: Request, call_next):
    # A cross-site HTML form cannot set this header. The server does not grant CORS access.
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("X-Portal-Request") != "1":
        return JSONResponse({"detail": "Open the portal to submit changes."}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
    return response


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class StudentInput(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("name")
    @classmethod
    def clean_name(cls, name):
        if not name.strip():
            raise ValueError("Enter a student name.")
        return name.strip()


class AttendanceInput(BaseModel):
    course_id: int = Field(gt=0)
    day: date
    status: Literal["Present", "Absent"]

    @field_validator("day")
    @classmethod
    def check_day(cls, day):
        if day > date.today():
            raise ValueError("Choose today or an earlier date.")
        return day


class MarksInput(BaseModel):
    course_id: int = Field(gt=0)
    assessment: str = Field(min_length=1, max_length=60)
    score: int = Field(ge=0, le=10000, strict=True)
    maximum: int = Field(gt=0, le=10000, strict=True)

    @field_validator("assessment")
    @classmethod
    def clean_assessment(cls, value):
        if not value.strip():
            raise ValueError("Enter an assessment name.")
        return value.strip()

    @model_validator(mode="after")
    def check_score(self):
        if self.score > self.maximum:
            raise ValueError("Marks earned cannot exceed the maximum.")
        return self


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request):
    token = request.cookies.get(COOKIE, "")
    with db.connect() as conn:
        row = conn.execute("""SELECT u.id, u.username, u.name, u.role FROM sessions s
                              JOIN users u ON u.id=s.user_id WHERE token_hash=? AND expires>?""",
                           (token_digest(token), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in.")
    return dict(row)


def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access is required.")
    return user


@app.get("/")
def home():
    return FileResponse(db.ROOT / "static" / "index.html")


@app.post("/api/login")
def login(data: Login, request: Request):
    with db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE username=?", (data.username.strip(),)).fetchone()
        if not user or not db.matches(data.password, user["password_hash"]):
            raise HTTPException(401, "Check your account ID and password.")
        now = int(time.time())
        old = token_digest(request.cookies.get(COOKIE, ""))
        conn.execute("DELETE FROM sessions WHERE expires<=? OR token_hash=?", (now, old))
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions VALUES(?,?,?)", (token_digest(token), user["id"], now + SESSION_TTL))
    response = JSONResponse({"ok": True})
    response.set_cookie(COOKIE, token, max_age=SESSION_TTL, httponly=True, samesite="strict", path="/")
    return response


@app.post("/api/logout")
def logout(request: Request):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_digest(request.cookies.get(COOKIE, "")),))
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE)
    return response


@app.get("/api/workspace")
def workspace(user=Depends(current_user)):
    with db.connect() as conn:
        courses = [dict(r) for r in conn.execute("SELECT * FROM courses ORDER BY id")]
        result = {"user": user, "courses": courses, "today": date.today().isoformat()}
        if user["role"] == "student":
            result["records"] = db.student_records(conn, user["id"])
        else:
            result["students"] = [dict(r) for r in conn.execute("""
                SELECT u.id, u.username, u.name, a.classes, a.present, m.earned, m.possible
                FROM users u
                LEFT JOIN (SELECT student_id, COUNT(*) classes, SUM(present) present
                           FROM attendance GROUP BY student_id) a ON a.student_id=u.id
                LEFT JOIN (SELECT student_id, SUM(score) earned, SUM(maximum) possible
                           FROM marks GROUP BY student_id) m ON m.student_id=u.id
                WHERE u.role='student' ORDER BY u.username COLLATE NOCASE""")]
        return result


@app.post("/api/students", status_code=201)
def create_student(data: StudentInput, _=Depends(admin)):
    try:
        with db.connect() as conn:
            student_id = conn.execute("INSERT INTO users(username,name,role,password_hash) VALUES(?,?,'student',?)",
                                      (data.username, data.name, db.hash_password(data.password))).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That account ID is already in use.") from None
    return {"id": student_id}


@app.get("/api/students/{student_id}")
def get_student(student_id: int, _=Depends(admin)):
    with db.connect() as conn:
        result = db.student_records(conn, student_id)
        if result is None:
            raise HTTPException(404, "Student not found.")
        return result


def verify_record_keys(conn, student_id, course_id):
    if not conn.execute("SELECT id FROM users WHERE id=? AND role='student'", (student_id,)).fetchone():
        raise HTTPException(404, "Student not found.")
    if not conn.execute("SELECT id FROM courses WHERE id=?", (course_id,)).fetchone():
        raise HTTPException(422, "Choose an existing course.")


@app.put("/api/students/{student_id}/attendance")
def save_attendance(student_id: int, data: AttendanceInput, _=Depends(admin)):
    with db.connect() as conn:
        verify_record_keys(conn, student_id, data.course_id)
        conn.execute("""INSERT INTO attendance VALUES(?,?,?,?)
                        ON CONFLICT(student_id,course_id,day) DO UPDATE SET present=excluded.present""",
                     (student_id, data.course_id, data.day.isoformat(), data.status == "Present"))
    return {"ok": True}


@app.put("/api/students/{student_id}/marks")
def save_marks(student_id: int, data: MarksInput, _=Depends(admin)):
    with db.connect() as conn:
        verify_record_keys(conn, student_id, data.course_id)
        conn.execute("""INSERT INTO marks VALUES(?,?,?,?,?)
                        ON CONFLICT(student_id,course_id,assessment) DO UPDATE SET
                        score=excluded.score, maximum=excluded.maximum""",
                     (student_id, data.course_id, data.assessment, data.score, data.maximum))
    return {"ok": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Campusfolio local college portal")
    commands = parser.add_subparsers(dest="command")
    reset = commands.add_parser("reset-password", help="Set a new password on this computer")
    reset.add_argument("username")
    args = parser.parse_args()
    if args.command == "reset-password":
        if not (db.DATA / "portal.sqlite3").exists():
            parser.exit(1, "Start the portal once to create the accounts.\n")
        password = getpass.getpass("New password (10–128 characters): ")
        if not 10 <= len(password) <= 128 or password != getpass.getpass("Confirm new password: "):
            parser.exit(1, "Check the length and type the same password twice.\n")
        try:
            db.replace_password(args.username, password)
        except ValueError as exc:
            parser.exit(1, f"{exc}\n")
        print("Password updated.")
    else:
        uvicorn.run(app, host="127.0.0.1", port=8000)
