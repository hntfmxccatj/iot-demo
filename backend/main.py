"""
backend/main.py
FastAPI application entry point.

Responsibilities:
  1. Start MQTT subscriber (background thread)
  2. Serve REST API endpoints for frontend data queries
  3. Serve WebSocket endpoint for real-time sensor push
  4. Serve static frontend files (when frontend is ready)
"""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

# Ensure project root is on sys.path for `backend.*` imports
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from backend.config import BACKEND_HOST, BACKEND_PORT
from backend.services.db_handler import DBHandler
from backend.services.mqtt_handler import MQTTHandler


# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------

class ConnectionManager:
    """Manages active WebSocket connections for real-time broadcast."""

    def __init__(self):
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.append(ws)
        print(f"[ws] Client connected ({len(self._connections)} active)")

    def disconnect(self, ws: WebSocket):
        self._connections.remove(ws)
        print(f"[ws] Client disconnected ({len(self._connections)} active)")

    async def broadcast(self, data: dict):
        """Send data to all connected WebSocket clients."""
        message = json.dumps(data, ensure_ascii=False)
        dead = []
        for ws in self._connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.remove(ws)


# ---------------------------------------------------------------------------
# Global instances
# ---------------------------------------------------------------------------

db: DBHandler | None = None
mqtt_handler: MQTTHandler | None = None
ws_manager = ConnectionManager()


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB handler + MQTT subscriber. Shutdown: cleanup."""
    global db, mqtt_handler

    print("=" * 60)
    print("  IoT Demo Backend Starting")
    print("=" * 60)

    # 1. Database handler
    db = DBHandler()

    # 2. MQTT handler (with WebSocket broadcast)
    loop = asyncio.get_event_loop()
    mqtt_handler = MQTTHandler(db, broadcast_func=ws_manager.broadcast)
    mqtt_handler.start(loop)

    print(f"[main] Backend ready — http://{BACKEND_HOST}:{BACKEND_PORT}")
    print("=" * 60)

    yield  # App runs

    # Shutdown
    print("\n[main] Shutting down ...")
    if mqtt_handler:
        mqtt_handler.stop()
    if db:
        db.close()
    print("[main] Goodbye.")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="IoT Demo Backend",
    description="Industrial IoT monitoring: sensor data, alarms, real-time WebSocket",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# REST API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Health check."""
    return {"status": "ok", "mqtt_stats": mqtt_handler.stats if mqtt_handler else {}}


@app.get("/api/sensors")
async def get_sensors():
    """Get all sensors with their asset element info."""
    sensors = db.get_sensors_with_assets()
    return {"sensors": sensors}


@app.get("/api/sensors/{sensor_id}/history")
async def get_sensor_history(
    sensor_id: str,
    metric_type: str = Query(..., description="e.g. temperature, humidity"),
    duration: str = Query("1h", description="Time range, e.g. 30m, 1h, 24h"),
):
    """Query InfluxDB for historical sensor readings."""
    records = db.query_history(sensor_id, metric_type, duration)
    return {"sensor_id": sensor_id, "duration": duration, "count": len(records), "data": records}


@app.get("/api/alarms")
async def get_alarms(limit: int = Query(50, le=500)):
    """Get recent alarm logs from MySQL."""
    logs = db.get_alarm_logs(limit)
    return {"count": len(logs), "alarms": logs}


@app.get("/api/assets")
async def get_assets():
    """Get the full asset topology tree."""
    tree = db.get_asset_tree()
    return {"assets": tree}


# ---------------------------------------------------------------------------
# Pydantic models for request bodies
# ---------------------------------------------------------------------------

class ResolveAlarmRequest(BaseModel):
    pass  # PATCH with path param, no body needed


# ---------------------------------------------------------------------------
# New API Endpoints (for frontend)
# ---------------------------------------------------------------------------

@app.get("/api/sensors/latest")
async def get_sensors_latest():
    """Get all sensors with their latest reading value (one-shot init)."""
    sensors = db.get_sensors_latest()
    return {"sensors": sensors}


@app.get("/api/assets/tree")
async def get_assets_tree():
    """Get asset topology as nested tree structure."""
    tree = db.get_asset_tree_nested()
    return {"assets": tree}


@app.get("/api/alarms/stats")
async def get_alarm_stats(hours: int = Query(24, ge=1, le=720)):
    """Get alarm count grouped by sensor for the past N hours."""
    stats = db.get_alarm_stats(hours)
    return {"hours": hours, "stats": stats}


@app.patch("/api/alarms/{alarm_id}/resolve")
async def resolve_alarm(alarm_id: int):
    """Mark an alarm as resolved."""
    ok = db.resolve_alarm(alarm_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Alarm not found or already resolved")
    return {"status": "ok", "alarm_id": alarm_id}


# ---------------------------------------------------------------------------
# WebSocket Endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Real-time sensor data push. Frontend connects here for live updates."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive; optionally receive client messages
            data = await websocket.receive_text()
            # Echo back for ping/pong health check
            if data == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


# ---------------------------------------------------------------------------
# Static files (frontend placeholder)
# ---------------------------------------------------------------------------

_STATIC_DIR = Path(__file__).parent / "static"
if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host=BACKEND_HOST,
        port=BACKEND_PORT,
        reload=True,
    )
