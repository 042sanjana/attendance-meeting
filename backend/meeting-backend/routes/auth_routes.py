from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import sqlite3
from pathlib import Path
import re
import bcrypt

from security import create_access_token

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

# ==========================
# Models
# ==========================

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# ==========================
# DB Path
# ==========================

MEETING_DB = Path(__file__).resolve().parents[1] / "meeting.db"


def normalize_mphasis_email(email: str) -> str:
    normalized_email = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@mphasis\.com", normalized_email):
        raise HTTPException(
            status_code=400,
            detail="Use a valid @mphasis.com email address"
        )
    return normalized_email


# ==========================
# Register
# ==========================

@router.post("/register")
def register_user(data: RegisterRequest):

    normalized_email = normalize_mphasis_email(data.email)

    conn = sqlite3.connect(str(MEETING_DB))
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id FROM users WHERE lower(email)=?",
        (normalized_email,)
    )

    if cursor.fetchone():

        conn.close()

        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    hashed_password = bcrypt.hashpw(
        data.password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    cursor.execute(
        """
        INSERT INTO users(
            name,
            email,
            password,
            password_hash
        )
        VALUES(?,?,?,?)
        """,
        (
            data.name.strip(),
            normalized_email,
            None,
            hashed_password
        )
    )

    user_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return {
        "access_token": None,
        "user": {
            "id": user_id,
            "name": data.name.strip(),
            "email": normalized_email
        },
        "message": "Registration successful. You can now login."
    }


# ==========================
# Login
# ==========================

@router.post("/login")
def login_user(data: LoginRequest):

    normalized_email = normalize_mphasis_email(data.email)

    conn = sqlite3.connect(str(MEETING_DB))
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT
            id,
            name,
            email,
            password_hash
        FROM users
        WHERE lower(email)=?
        """,
        (
            normalized_email,
        )
    )

    user = cursor.fetchone()

    conn.close()

    if not user:

        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )

    password_hash = user[3]
    password_valid = False
    if password_hash:
        try:
            password_valid = bcrypt.checkpw(
                data.password.encode("utf-8"),
                password_hash.encode("utf-8")
            )
        except ValueError:
            password_valid = False

    if not password_valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials"
        )

    token = create_access_token(
        {
            "user_id": user[0]
        }
    )

    return {
        "access_token": token,
        "user": {
            "id": user[0],
            "name": user[1],
            "email": user[2]
        }
    }