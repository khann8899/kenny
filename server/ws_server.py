import asyncio
import json
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from pathlib import Path

from bot.main import TradingBot
from bot.auth import login, verify_token, get_all_users, invite_user, remove_user

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Kenny v2")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
security = HTTPBearer()

config_path = Path(__file__).parent.parent / "config.json"
config = {}
if config_path.exists():
    with open(config_path) as f:
        config = json.load(f)

bot = TradingBot(
    api_key=config.get("binance_api_key", ""),
    api_secret=config.get("binance_api_secret", ""),
    strategy_params=config.get("strategy", {}),
    telegram_token=config.get("telegram_token", ""),
)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    payload = verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload

def require_admin(user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

class LoginRequest(BaseModel):
    username: str
    password: str

class InviteRequest(BaseModel):
    username: str
    password: str

@app.post("/api/auth/login")
def auth_login(req: LoginRequest):
    token = login(req.username, req.password)
    if not token:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    payload = verify_token(token)
    return {"token": token, "username": payload["username"], "role": payload["role"]}

@app.get("/api/auth/me")
def auth_me(user=Depends(get_current_user)):
    return user

@app.post("/api/bot/start")
def start_bot(user=Depends(require_admin)):
    bot.start()
    return {"status": "started"}

@app.post("/api/bot/stop")
def stop_bot(user=Depends(require_admin)):
    bot.stop()
    return {"status": "stopped"}

@app.post("/api/bot/leverage/{value}")
def set_leverage(value: int, user=Depends(require_admin)):
    bot.set_leverage(value)
    return {"leverage": bot.state.leverage}

@app.post("/api/bot/strategy")
def update_strategy(params: dict, user=Depends(require_admin)):
    bot.update_strategy(params)
    return {"status": "updated"}

@app.get("/api/admin/users")
def list_users(user=Depends(require_admin)):
    return get_all_users()

@app.post("/api/admin/invite")
def invite(req: InviteRequest, user=Depends(require_admin)):
    try:
        return invite_user(req.username, req.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/admin/users/{user_id}")
def delete_user(user_id: str, user=Depends(require_admin)):
    if remove_user(user_id):
        return {"status": "removed"}
    raise HTTPException(status_code=404, detail="User not found")

@app.get("/api/snapshot")
def snapshot(user=Depends(get_current_user)):
    return bot.get_snapshot()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001)
        return
    user = verify_token(token)
    if not user:
        await websocket.close(code=4001)
        return
    is_admin = user.get("role") == "admin"
    username = user.get("username", "unknown")
    await websocket.accept()
    bot.ws_clients.add(websocket)
    logger.info(f"WS connected: {username} ({'admin' if is_admin else 'viewer'}). Total: {len(bot.ws_clients)}")
    try:
        await websocket.send_text(json.dumps(bot.get_snapshot()))
    except Exception as e:
        logger.warning(f"Initial snapshot failed for {username}: {e}")
        bot.ws_clients.discard(websocket)
        return
    try:
        while True:
            raw = await websocket.receive_text()
            if not is_admin:
                continue
            try:
                msg = json.loads(raw)
                cmd = msg.get("command")
                if cmd == "start": bot.start()
                elif cmd == "stop": bot.stop()
                elif cmd == "set_leverage": bot.set_leverage(int(msg.get("value", 5)))
                elif cmd == "update_strategy": bot.update_strategy(msg.get("params", {}))
                elif cmd == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
                    continue
                await websocket.send_text(json.dumps(bot.get_snapshot()))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        bot.ws_clients.discard(websocket)
        logger.info(f"WS disconnected: {username}. Total: {len(bot.ws_clients)}")
    except Exception as e:
        logger.error(f"WS error for {username}: {e}")
        bot.ws_clients.discard(websocket)

@app.on_event("startup")
async def start_broadcast_loop():
    asyncio.create_task(broadcast_loop())

async def broadcast_loop():
    while True:
        await asyncio.sleep(2)
        if not bot.ws_clients:
            continue
        try:
            msg = json.dumps(bot.get_snapshot())
            dead = set()
            for ws in list(bot.ws_clients):
                try:
                    await ws.send_text(msg)
                except Exception:
                    dead.add(ws)
            bot.ws_clients -= dead
        except Exception as e:
            logger.warning(f"Broadcast error: {e}")

dashboard_path = Path(__file__).parent / "dashboard" / "dist"
if dashboard_path.exists():
    app.mount("/", StaticFiles(directory=str(dashboard_path), html=True), name="static")
