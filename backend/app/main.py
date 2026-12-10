import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from mqtt.consumer import run_consumer
from pydantic import BaseModel, Field
from routing import bpr

from . import auth, config, registry
from .demo import run_demo
from .models import Link, RouteRequest
from .state import TrafficState, default_links
from .ws import WSManager

log = logging.getLogger("api")

state = TrafficState()
state.links = default_links()
ws_manager = WSManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = []
    if config.MQTT_ENABLED:
        tasks.append(asyncio.create_task(run_consumer(state, ws_manager)))
    if config.DEMO_MODE:
        tasks.append(asyncio.create_task(run_demo(state, ws_manager)))
    if not config.AUTH_ENABLED:
        log.warning("AUTH_ENABLED=false: every REST and WebSocket endpoint is open to anyone")
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Traffic Backend (CE3)", version="0.2.0", lifespan=lifespan)
app.add_middleware(  # dev: let the Next.js dashboard on :3000 call us
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Everything on this router needs a valid login. /health and /auth/login stay public.
api = APIRouter(dependencies=[Depends(auth.current_user)])


@app.get("/health")
def health():
    return {"ok": True}


# ---- authentication ------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.post("/auth/login")
def login(body: LoginRequest, request: Request):
    ip = _client_ip(request)
    auth.check_rate_limit(ip, body.username)
    user = auth.store.verify(body.username, body.password)
    if user is None:
        auth.record_failure(ip, body.username)
        log.warning("login failed user=%.64r ip=%s", body.username, ip)
        raise HTTPException(401, "invalid username or password")
    auth.clear_failures(ip, body.username)
    token, ttl = auth.create_token(user)
    log.info("login ok user=%s role=%s ip=%s", user.username, user.role, ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl,
        "username": user.username,
        "role": user.role,
    }


@app.get("/auth/me")
def me(user: auth.User = Depends(auth.current_user)):  # noqa: B008
    return {"username": user.username, "role": user.role}


@app.post("/auth/ws-ticket")
def ws_ticket(user: auth.User = Depends(auth.current_user)):  # noqa: B008
    """One-time ticket for opening /ws (browsers cannot send an Authorization header there)."""
    return {"ticket": auth.issue_ticket(user), "expires_in": config.WS_TICKET_TTL_S}


# ---- telemetry / dashboard data ---------------------------------------------------------
@api.get("/registry")
def get_registry():
    """Every light: id, name, class, actuation, position, phases and camera lanes."""
    return registry.REGISTRY


@api.get("/intersections")
def list_intersections():
    return state.all_views()


@api.get("/intersections/{iid}")
def get_intersection(iid: str):
    if iid not in state.latest:
        raise HTTPException(404, f"unknown intersection {iid}")
    return state.intersection_view(iid)


@api.get("/intersections/{iid}/history")
def get_history(iid: str, approach: str, limit: int = 120):
    h = state.history.get((iid, approach))
    if h is None:
        raise HTTPException(404, "no history for that intersection/approach")
    return [{"ts": t, "queue_length_m": q, "occupancy_pct": o} for t, q, o in list(h)[-limit:]]


@api.get("/emergencies")
def list_emergencies():
    return [e.model_dump(mode="json") for e in state.emergencies.values()]


@api.get("/metrics")
def metrics():
    return state.metrics()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, ticket: str | None = None):
    user = auth.redeem_ticket(ticket) if config.AUTH_ENABLED else auth.User("anonymous", "admin")
    if user is None:
        log.warning("websocket rejected: missing, used or expired ticket")
        await ws.close(code=4401)  # before accept(): the handshake is refused
        return
    await ws_manager.connect(ws)
    log.info("websocket connected user=%s", user.username)
    # New clients get a snapshot first, then live deltas.
    await ws.send_json({"type": "snapshot", "data": {"intersections": state.all_views()}})
    try:
        while True:
            await ws.receive_text()  # keep-alive / ignore client messages
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
        log.info("websocket closed user=%s", user.username)


# ---- BPR route balancing -------------------------------------------------------------------
@api.get("/links")
def list_links():
    return list(state.links.values())


@api.put("/links/{link_id}", dependencies=[Depends(auth.require_admin)])
def upsert_link(link_id: str, link: Link):
    if link.id != link_id:
        raise HTTPException(400, "id in path and body differ")
    state.links[link_id] = link
    return link


@api.post("/route/recommend")
def recommend(req: RouteRequest):
    routes: dict[str, list[Link]] = {}
    for r in req.routes:
        missing = [lid for lid in r.link_ids if lid not in state.links]
        if missing:
            raise HTTPException(422, f"route {r.id}: unknown links {missing}")
        routes[r.id] = [state.links[lid] for lid in r.link_ids]
    result = {"ranked": bpr.rank_routes(routes)}
    if req.demand_vph:
        result["balanced_split_vph"] = bpr.incremental_assignment(
            routes, req.demand_vph, req.increments
        )
    return result


app.include_router(api)
