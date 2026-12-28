import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from mqtt.consumer import MqttPublisher, run_consumer
from pydantic import BaseModel, Field
from routing import bpr

from . import ai_control, auth, config, firebase_auth, registry
from .contracts.models import CameraFlow
from .demo import run_demo
from .hub import Hub
from .logstore import LogStore
from .models import CameraDetail, CameraHistoryPoint, CameraSummary, Link, RouteRequest
from .state import TrafficState, default_links
from .ws import WSManager

log = logging.getLogger("api")

state = TrafficState()
state.links = default_links()
ws_manager = WSManager()
publisher = MqttPublisher()
hub = Hub(state, ws_manager, publisher)


async def _housekeeping() -> None:
    while True:
        await asyncio.sleep(1)
        try:
            await hub.housekeeping()
        except Exception:  # must keep running: it ends stale emergency trips
            log.exception("housekeeping failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(_housekeeping())]
    if config.MQTT_ENABLED:
        tasks.append(asyncio.create_task(run_consumer(hub, publisher)))
    if config.DEMO_MODE:
        tasks.append(asyncio.create_task(run_demo(hub)))
    if not config.AUTH_ENABLED:
        log.warning("AUTH_ENABLED=false: every REST and WebSocket endpoint is open to anyone")
    yield
    for t in tasks:
        t.cancel()
        with suppress(asyncio.CancelledError):
            await t


app = FastAPI(title="Traffic Backend (CE3)", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)

# `public` needs no login, everything on `api` does. Both are mounted under /api/v1 (see below).
public = APIRouter()
api = APIRouter(dependencies=[Depends(auth.current_user)])


# ---- operations: for Docker and monitoring, outside the versioned API ---------------------
@app.get("/health")
def health():
    """The process is alive."""
    return {"ok": True}


@app.get("/ready")
def ready(response: Response):
    """The service can do its job: the broker is connected (when MQTT is enabled)."""
    checks = {"mqtt": state.mqtt_connected if config.MQTT_ENABLED else "disabled"}
    ok = all(checks.values())
    response.status_code = 200 if ok else 503
    return {"ready": ok, "checks": checks}


@app.get("/prometheus", include_in_schema=False)
def prometheus():
    """Counters and gauges in the Prometheus text format. Holds totals only, no traffic data."""
    lines = []
    metrics = state.prometheus(len(ws_manager.clients)) | hub.cameras.prometheus()
    for name, (kind, value) in metrics.items():
        lines += [f"# TYPE corridor_{name} {kind}", f"corridor_{name} {value}"]
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


# ---- authentication ------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@public.post("/auth/login")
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


class FirebaseLoginRequest(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)


@public.post("/auth/firebase")
def login_firebase(body: FirebaseLoginRequest, request: Request):
    """Mobile app: exchange a Firebase ID token for the normal backend token."""
    if not firebase_auth.enabled():
        raise HTTPException(404, "Firebase sign-in is not enabled")
    ip = _client_ip(request)
    auth.check_rate_limit(ip, "firebase")
    try:
        user = firebase_auth.user_from_claims(firebase_auth.verify_id_token(body.id_token))
    except HTTPException as exc:
        if exc.status_code in (401, 403):
            auth.record_failure(ip, "firebase")
        log.warning("firebase login refused status=%s ip=%s", exc.status_code, ip)
        raise
    auth.clear_failures(ip, "firebase")
    token, ttl = auth.create_token(user)
    log.info("firebase login ok user=%s role=%s ip=%s", user.username, user.role, ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl,
        "username": user.username,
        "role": user.role,
    }


@api.get("/auth/me")
def me(user: auth.User = Depends(auth.current_user)):  # noqa: B008
    return {"username": user.username, "role": user.role}


@api.post("/auth/logout", status_code=204)
def logout(user: auth.User = Depends(auth.current_user)) -> None:  # noqa: B008
    """Revoke the token that made this call."""
    auth.revoke(user)
    log.info("logout user=%s", user.username)


@api.post("/auth/ws-ticket")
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


@api.get("/signals")
def list_signals():
    """Per light: the last accepted command and what the controller reports."""
    return list(state.signals.values())


@api.get("/devices")
def list_devices():
    """Last heartbeat of every edge device, controller, V2I gateway and the AI."""
    return list(state.devices.values())


Limit = Annotated[int, Query(ge=1, le=1000)]


@api.get("/commands")
def list_commands(
    limit: Limit = 100,
    intersection_id: str | None = None,
    correlation_id: str | None = None,
    decision: Literal["forwarded", "sim_only", "not_delivered", "rejected"] | None = None,
):
    """Signal commands and what the gateway decided, newest first."""
    return LogStore.query(
        hub.logs.commands,
        limit,
        intersection_id=intersection_id,
        correlation_id=correlation_id,
        decision=decision,
    )


@api.get("/briefings")
def list_briefings(limit: Limit = 1):
    """Operator briefings written by the AI from the logs, newest first."""
    return LogStore.query(hub.logs.briefings, limit)


@api.get("/logs")
def list_logs(
    limit: Limit = 100,
    intersection_id: str | None = None,
    correlation_id: str | None = None,
    event_type: str | None = None,
    component: str | None = None,
    severity: str | None = None,
):
    """System log events of every module, newest first."""
    return LogStore.query(
        hub.logs.events,
        limit,
        intersection_id=intersection_id,
        correlation_id=correlation_id,
        event_type=event_type,
        component=component,
        severity=severity,
    )


@api.get("/metrics")
def metrics():
    """Intersection counters and, apart under `cameras`, the live camera counters."""
    return {**state.metrics(), "cameras": hub.cameras.metrics()}


# ---- live IZUM cameras: observability only, never used for control -------------------------
CAMERA_STATES = ("STARTING", "ONLINE", "DEGRADED", "FROZEN", "OFFLINE", "BACKOFF", "STALE")


@api.get("/cameras", response_model=list[CameraSummary], responses={422: {}})
def list_cameras(
    state: Annotated[
        str | None,
        Query(description="comma-separated states; UNKNOWN = no message yet", max_length=120),
    ] = None,
    mode: Annotated[Literal["stream", "snapshot"] | None, Query()] = None,
    mapped: Annotated[bool | None, Query(description="has a light mapping")] = None,
    intersection: Annotated[str | None, Query(pattern=r"^[a-z][a-z0-9_]{2,47}$")] = None,
    has_roi: Annotated[bool | None, Query()] = None,
):
    """Registered and seen cameras: mapping, provenance, health, stale flag, sampling, latest
    lanes. Without filters, every camera (unchanged from before the fleet)."""
    states = None
    if state is not None:
        states = {x.strip().upper() for x in state.split(",") if x.strip()}
        if unknown := states - {*CAMERA_STATES, "UNKNOWN"}:
            raise HTTPException(422, f"unknown state {sorted(unknown)[0]!r}")
    return hub.cameras.summaries(states, mode, mapped, intersection, has_roi)


@api.get("/cameras/{camera_id}", response_model=CameraDetail, responses={404: {}})
def get_camera(camera_id: str):
    """The latest observation with its boxes (numbers only). Class counts keep null."""
    if not hub.cameras.known(camera_id):
        raise HTTPException(404, "unknown camera")
    return hub.cameras.detail(camera_id)


@api.get(
    "/cameras/{camera_id}/history", response_model=list[CameraHistoryPoint], responses={404: {}}
)
def get_camera_history(
    camera_id: str,
    lane: Annotated[
        str, Query(min_length=1, max_length=64, description="lane id or 1-based index")
    ],
    limit: Limit = 600,
):
    """One lane at 1 Hz, oldest first (at most CAMERA_HISTORY_LEN samples)."""
    if not hub.cameras.known(camera_id):
        raise HTTPException(404, "unknown camera")
    rows = hub.cameras.history(camera_id, lane, limit)
    if rows is None:
        raise HTTPException(404, "unknown lane")
    return rows


@api.get("/cameras/{camera_id}/flows", response_model=list[CameraFlow], responses={404: {}})
def get_camera_flows(
    camera_id: str,
    window_s: Annotated[Literal[60, 300], Query(description="bin length: 60 or 300 s")] = 300,
    limit: Limit = 288,
):
    """Completed count bins (vehicles that passed each lane's count line), oldest first, at
    most CAMERA_FLOW_BINS per window. Empty for cameras without tracking. Observability only
    (ADR 0006)."""
    if not hub.cameras.known(camera_id):
        raise HTTPException(404, "unknown camera")
    return hub.cameras.flows(camera_id, window_s, limit)


# ---- runtime control of the AI and its simulation (DRAFT ai/control, ADR 0009) ------------
@api.post("/ai/control", status_code=202, response_model=ai_control.ControlAccepted,
          responses={403: {}, 422: {}, 429: {}, 503: {}})  # fmt: skip
async def post_ai_control(
    req: ai_control.ControlRequest, user: auth.User = Depends(auth.require_operator)  # noqa: B008
):
    """Switch the controller (at a phase boundary), the scenario, the simulation speed, send an
    emergency vehicle into the simulation, or reset it. Admin or operator; audited; rate-limited
    per user. The ai-bridge answers in `GET /ai/runtime` and the `ai_runtime` WebSocket event."""
    if not ai_control.limiter.allow(user.username):
        raise HTTPException(429, "too many control commands, wait a minute")
    try:
        body = ai_control.payload(req, user)
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:200]) from exc
    if not state.mqtt_connected and not config.DEMO_MODE:
        raise HTTPException(503, "broker not connected")
    published = await hub.control(body, user.username)
    return {"command_id": body["command_id"], "command": body["command"], "published": published}


@api.get("/ai/runtime")
def get_ai_runtime():
    """The ai-bridge's last runtime report (controller, scenario, demand source, speed, answer
    to the last command); null before the bridge reported."""
    return state.ai_runtime


@api.get("/ai/metrics")
def get_sim_metrics():
    """What the running twin measures (SIMULATION, ADR 0011): the latest report, null before the
    first one, and the trail of the current run for the MFD."""
    return {"latest": state.sim_metrics, "trail": list(state.sim_trail)}


@api.get("/system/performance")
def system_performance():
    """Measured in this process or by the broker, last 60 s; null = not measured yet."""
    uptime = time.time() - state.started
    return hub.perf.view(uptime, state.rejected_count, len(ws_manager.clients))


@public.websocket("/ws")
async def ws_endpoint(ws: WebSocket, ticket: str | None = None):
    user = auth.redeem_ticket(ticket) if config.AUTH_ENABLED else auth.User("anonymous", "admin")
    if user is None:
        log.warning("websocket rejected: missing, used or expired ticket")
        await ws.close(code=4401)  # before accept(): the handshake is refused
        return
    await ws_manager.connect(ws)
    log.info("websocket connected user=%s", user.username)
    # New clients get a snapshot first, then live deltas.
    await ws.send_json(
        {
            "type": "snapshot",
            "data": {
                "intersections": state.all_views(),
                "signals": list(state.signals.values()),
                "cameras": [c.model_dump(mode="json") for c in hub.cameras.summaries()],
                "ai_runtime": state.ai_runtime,
                "sim_metrics": state.sim_metrics,
            },
        }
    )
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


@api.post("/route/recommend", dependencies=[Depends(auth.require_operator)])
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


for router in (public, api):
    app.include_router(router, prefix="/api/v1")
    # DEPRECATED unversioned paths, kept for existing clients. To be removed (owner: Ario).
    app.include_router(router, include_in_schema=False)
