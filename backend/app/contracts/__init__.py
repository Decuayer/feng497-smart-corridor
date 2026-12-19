"""Contract code (DRAFT v0.2): generated models and registry, plus the type -> payload map.

Update models.py and registry.json with scripts/generate_contract_models.py.
"""

from pydantic import BaseModel, model_validator

from . import models


class AiControlChecked(models.AiControl):
    """AiControl plus the schema's if/then rules, which the generated model cannot express."""

    @model_validator(mode="after")
    def _needed(self):
        need = {
            "set_controller": ("controller",),
            "set_scenario": ("scenario",),
            "set_speed": ("speed",),
            "dispatch_emergency": ("route_id", "vehicle_type"),
            "set_demand": ("demand_pct",),
            "inject_incident": ("link_id", "lane", "duration_s"),
            "set_shadow": ("enabled",),
        }.get(getattr(self.command, "value", self.command), ())
        if missing := [f for f in need if getattr(self, f) is None]:
            raise ValueError(f"{self.command} needs {', '.join(missing)}")
        return self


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
    # DRAFT (ADR 0009): runtime commands, backend -> ai-bridge (app/ai_control.py).
    "ai_control": AiControlChecked,
    # DRAFT (ADR 0011): what the running twin measures, ai-bridge -> backend. Display only.
    "sim_metrics": models.SimMetrics,
}
