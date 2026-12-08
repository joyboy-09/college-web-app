"""SQLite storage, account creation and sample academic records."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CAMPUSFOLIO_DATA", ROOT / "instance"))
ROUNDS = 600_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT COLLATE NOCASE UNIQUE NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','student')),
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attendance (
    student_id INTEGER NOT NULL REFERENCES users(id),
    course_id INTEGER NOT NULL REFERENCES courses(id),
    day TEXT NOT NULL, present INTEGER NOT NULL CHECK(present IN (0,1)),
    PRIMARY KEY(student_id, course_id, day)
);
CREATE TABLE IF NOT EXISTS marks (
    student_id INTEGER NOT NULL REFERENCES users(id),
    course_id INTEGER NOT NULL REFERENCES courses(id),
    assessment TEXT COLLATE NOCASE NOT NULL,
    score INTEGER NOT NULL, maximum INTEGER NOT NULL,
    CHECK(maximum > 0 AND score BETWEEN 0 AND maximum),
    PRIMARY KEY(student_id, course_id, assessment)
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);
"""

@contextmanager
def connect():
    conn = sqlite3.connect(DATA / "portal.sqlite3", timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    return salt.hex() + ":" + derived.hex()


def matches(password, stored):
    salt, _ = stored.split(":")
    return hmac.compare_digest(stored, hash_password(password, bytes.fromhex(salt)))


def initialize():
    DATA.mkdir(parents=True, exist_ok=True)
    credentials = []
    with connect() as db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return credentials
        samples = [("admin", "Portal Administrator", "admin"),
                   ("STU001", "Mira Shah", "student"),
                   ("STU002", "Arun Rao", "student"),
                   ("STU003", "Isha Roy", "student")]
        db.executemany("INSERT INTO courses(code,name) VALUES(?,?)", [
            ("CS201", "Data Structures"), ("AI202", "Machine Learning"),
            ("CS203", "Computer Networks"), ("MA204", "Probability & Statistics")])
        courses = db.execute("SELECT id FROM courses ORDER BY id").fetchall()
        today = date.today()
        for index, (username, name, role) in enumerate(samples):
            password = secrets.token_urlsafe(12)
            student = db.execute("INSERT INTO users(username,name,role,password_hash) VALUES(?,?,?,?)",
                                 (username, name, role, hash_password(password))).lastrowid
            credentials.append((username, role, password))
            if role == "admin":
                continue
            for course_index, course in enumerate(courses):
                for week in range(4):
                    day = today - timedelta(days=1 + course_index + 7 * week)
                    present = (week + index + course_index) % 5 != 0
                    db.execute("INSERT INTO attendance VALUES(?,?,?,?)",
                               (student, course["id"], day.isoformat(), present))
                db.executemany("INSERT INTO marks VALUES(?,?,?,?,?)", [
                    (student, course["id"], "Quiz 1", 13 + (index + course_index) % 7, 20),
                    (student, course["id"], "Midterm", 36 + (index * 2 + course_index) % 13, 50)])
    return credentials


def replace_password(username, password):
    with connect() as db:
        row = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            raise ValueError("Account not found.")
        db.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(password), row["id"]))
        db.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))


def student_records(db, student_id):
    student = db.execute("SELECT id, username, name FROM users WHERE id=? AND role='student'",
                         (student_id,)).fetchone()
    if not student:
        return None
    attendance = db.execute("""SELECT course_id, day, present FROM attendance WHERE student_id=?
                               ORDER BY day DESC, course_id""", (student_id,))
    marks = db.execute("""SELECT course_id, assessment, score, maximum FROM marks WHERE student_id=?
                          ORDER BY course_id, assessment COLLATE NOCASE""", (student_id,))
    return {"student": dict(student), "attendance": [dict(r) for r in attendance],
            "marks": [dict(r) for r in marks]}
