"""Contract code (DRAFT v0.2): generated models and registry, plus the type -> payload map.

Update models.py and registry.json with scripts/generate_contract_models.py.
"""

from pydantic import BaseModel

from . import models

PAYLOADS: dict[str, type[BaseModel]] = {
    "queue_telemetry": models.QueueTelemetry,
    "device_status": models.DeviceStatus,
    "v2i_emergency_raw": models.V2iEmergencyRaw,
    "emergency_request": models.EmergencyRequest,
    "signal_command": models.SignalCommand,
    "controller_state": models.ControllerState,
    "system_log_event": models.SystemLogEvent,
    "operator_briefing": models.OperatorBriefing,
    # DRAFT: live IZUM camera telemetry, observability only (app/cameras.py).
    "camera_observation": models.CameraObservation,
    "camera_health": models.CameraHealth,
}
