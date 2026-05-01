import os
import jwt
import bcrypt
import json
import time
import uuid
from pathlib import Path
from typing import Optional

SECRET_KEY = os.environ.get("KENNY_SECRET_KEY", "dev-secret-change-in-production")
TOKEN_EXPIRY = 30 * 24 * 60 * 60  # 30 days
USERS_FILE = Path(__file__).parent.parent / "users.json"

def _load_users() -> dict:
    if not USERS_FILE.exists():
        admin = {
            "id": str(uuid.uuid4()),
            "username": "khan",
            "password": bcrypt.hashpw("kenny2024".encode(), bcrypt.gensalt()).decode(),
            "role": "admin",
            "created_at": time.time()
        }
        data = {"users": [admin]}
        with open(USERS_FILE, "w") as f:
            json.dump(data, f, indent=2)
        return data
    with open(USERS_FILE) as f:
        return json.load(f)

def _save_users(data: dict):
    with open(USERS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def login(username: str, password: str) -> Optional[str]:
    data = _load_users()
    for user in data["users"]:
        if user["username"] == username:
            if bcrypt.checkpw(password.encode(), user["password"].encode()):
                token = jwt.encode({
                    "user_id": user["id"],
                    "username": user["username"],
                    "role": user["role"],
                    "exp": time.time() + TOKEN_EXPIRY
                }, SECRET_KEY, algorithm="HS256")
                return token
    return None

def verify_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        if payload["exp"] < time.time():
            return None
        return payload
    except Exception:
        return None

def get_all_users() -> list:
    data = _load_users()
    return [{"id": u["id"], "username": u["username"], "role": u["role"]} for u in data["users"]]

def invite_user(username: str, password: str) -> dict:
    data = _load_users()
    for u in data["users"]:
        if u["username"] == username:
            raise ValueError(f"Username '{username}' already exists")
    user = {
        "id": str(uuid.uuid4()),
        "username": username,
        "password": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
        "role": "viewer",
        "created_at": time.time()
    }
    data["users"].append(user)
    _save_users(data)
    return {"id": user["id"], "username": user["username"], "role": user["role"]}

def remove_user(user_id: str) -> bool:
    data = _load_users()
    original = len(data["users"])
    data["users"] = [u for u in data["users"] if u["id"] != user_id or u["role"] == "admin"]
    if len(data["users"]) < original:
        _save_users(data)
        return True
    return False

def change_password(user_id: str, new_password: str) -> bool:
    data = _load_users()
    for user in data["users"]:
        if user["id"] == user_id:
            user["password"] = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
            _save_users(data)
            return True
    return False
