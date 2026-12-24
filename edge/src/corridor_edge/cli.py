"""Command line: python -m corridor_edge <command>"""

import asyncio
import json
import logging
import re
import signal
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import typer

from . import check_opencv_install, paths
from .logs import use_json_logs

GUARD_EXIT = 3  # a live command was stopped by a server guard (flow/schedule.py)
app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)

_DURATION = re.compile(r"(\d+(?:\.\d+)?)(s|m|h)")


def parse_duration(text: str) -> float:
    """ "90s", "10m" or "6h" in seconds."""
    match = _DURATION.fullmatch(text.strip().lower())
    if not match or float(match[1]) <= 0:
        raise typer.BadParameter(f"{text!r}: use a number with s, m or h, e.g. 10m")
    return float(match[1]) * {"s": 1, "m": 60, "h": 3600}[match[2]]


def _fail(error: Exception) -> typer.Exit:
    typer.secho(f"error: {error}", fg="red", err=True)
    return typer.Exit(1)


@app.callback()
def _main() -> None:
    check_opencv_install()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines contain the URLs


@app.command("import-cameras")
def import_cameras_command(
    xlsx: Path = paths.CAMERAS_XLSX,
    registry: Path = paths.REGISTRY,
    streams: Path = paths.STREAMS_LOCAL,
    intersections: Path = paths.INTERSECTIONS,
    review: Path = paths.CAMERA_REVIEW,
) -> None:
    """Camera workbook -> cameras.yaml (committed) and cameras.local.yaml (URLs, local only)."""
    from .cameras.importer import import_cameras
    from .cameras.mapping import PilotArea
    from .cameras.registry import save_registry, save_streams
    from .cameras.review import Reviews, apply_reviews

    try:
        result = import_cameras(xlsx, PilotArea.load(intersections))
        if review.exists():
            reviewed = Reviews.load(review)
            result.registry = apply_reviews(result.registry, reviewed)
            typer.echo(f"applied {len(reviewed.cameras)} reviewed cameras from {review.name}")
    except (OSError, ValueError) as exc:
        raise _fail(exc) from exc
    save_registry(result.registry, registry)
    save_streams(result.streams, streams)
    cameras = result.registry.cameras
    typer.echo(f"{len(cameras)} cameras, {len(result.streams.streams)} with a stream URL")
    for group in result.duplicate_streams:
        typer.echo(f"shared stream: {', '.join(group)}")
    for label, ids in (
        ("without coordinates", result.missing_coordinates),
        ("without URL", result.missing_urls),
        ("renamed (same name twice)", result.renamed_ids),
    ):
        typer.echo(f"{label} ({len(ids)}): {', '.join(ids) or '-'}")
    typer.echo("\nproposed mapping (unverified):")
    for c in sorted(
        (c for c in cameras if c.intersection),
        key=lambda c: (c.intersection.id, c.intersection.distance_m),
    ):
        link = c.intersection
        also = ", ".join(f"{n.id} {n.distance_m} m" for n in link.also_near)
        typer.echo(
            f"  {link.id:16} {link.relation:5} {link.distance_m:4} m  {c.id:20} "
            f"name_match={str(link.name_match).lower():5} url={'yes' if c.has_stream else 'no':3} "
            f"{c.manual_status.value}" + (f"  (also near {also})" if also else "")
        )


probe_app = typer.Typer(
    invoke_without_command=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="Test every camera that has a stream URL (or `probe ramp`: the ramp test).",
)
app.add_typer(probe_app, name="probe")


@probe_app.callback()
def probe(
    ctx: typer.Context,
    repeat_every: str = typer.Option("", help="Repeat, 1h or more. Needs --duration."),
    duration: str = typer.Option("", help="Total time, e.g. 6h."),
    run_id: str = typer.Option("", help="Same id again = continue that run. Default: the time."),
    camera: Annotated[
        list[str] | None, typer.Option(help="Only these camera ids, in this order.")
    ] = None,
    save_thumbnails: bool = typer.Option(False, help="Local pictures and a contact sheet."),
    config: Path = paths.PROBE_CONFIG,
) -> None:
    """Test every camera that has a stream URL, whatever its manual status says."""
    if ctx.invoked_subcommand is not None:
        return
    from .cameras.mapping import PilotArea
    from .cameras.registry import load_registry, load_streams, unique_streams
    from .cameras.state import CameraStates
    from .probe.models import ProbeSettings
    from .probe.runner import RateLimited, RoundGap, ServerDrop, run_probe
    from .probe.store import AlreadyRunning, RunMeta, RunStore, single_instance
    from .probe.summary import write_summary
    from .probe.thumbnails import contact_sheet, save_thumbnail

    if bool(repeat_every) != bool(duration):
        raise typer.BadParameter("--repeat-every and --duration belong together")
    run_id = run_id or f"{datetime.now():%Y-%m-%d_%H%M}"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise typer.BadParameter("--run-id: letters, digits, - and _ only")
    every = parse_duration(repeat_every) if repeat_every else None
    rounds = max(1, round(parse_duration(duration) / every)) if every else 1
    meta = RunMeta(run_id=run_id, rounds=rounds, repeat_every_s=every)
    pictures = paths.THUMBNAILS / run_id

    try:
        settings = ProbeSettings.load(config)
        if every and every < settings.min_round_gap_s:
            raise ValueError(f"--repeat-every: at least {settings.min_round_gap_s / 60:.0f}m")
        registry = load_registry(paths.REGISTRY)
        cameras = registry.cameras
        if camera:
            if unknown := set(camera) - set(registry.by_id()):
                raise ValueError(f"unknown camera ids: {sorted(unknown)}")
            cameras = [registry.by_id()[i] for i in dict.fromkeys(camera)]
        streams = unique_streams(cameras, load_streams(paths.STREAMS_LOCAL))
        if not streams:
            raise ValueError("none of the selected cameras has a stream URL")
        with single_instance(paths.PROBE_RAW / ".lock"):
            store = RunStore(paths.PROBE_RAW / run_id).load()
            if (old := store.meta()) and old != meta:
                raise ValueError(f"run {run_id} exists with other settings: {old}")
            store.start(meta)
            typer.echo(f"run {run_id}: {len(streams)} unique streams, {rounds} round(s)")
            on_picture = None
            if save_thumbnails:

                def on_picture(record, image) -> None:
                    save_thumbnail(image, pictures / f"{record.camera_ids[0]}.jpg")

            job = run_probe(
                streams,
                meta,
                store,
                settings,
                on_picture,
                states=CameraStates.load(paths.CAMERA_STATE),
                on_state=lambda states: states.save(paths.CAMERA_STATE),
                gap=RoundGap(paths.LAST_ROUND, settings.min_round_gap_s),
                keep_order=bool(camera),
            )
            stopped = None
            try:
                asyncio.run(job)
            except ServerDrop as exc:  # the results so far are still worth a summary
                stopped = exc
            for path in write_summary(registry, store, paths.PROBE_REPORTS):
                typer.echo(f"wrote {path}")
            if stopped:
                raise stopped
            if save_thumbnails:
                sheet = pictures / "contact_sheet.jpg"
                area = PilotArea.load(paths.INTERSECTIONS)
                count = contact_sheet(registry, area, pictures, sheet)
                typer.echo(f"wrote {sheet} ({count} cameras, local only)")
    except KeyboardInterrupt:
        typer.echo(f"stopped; continue with the same command and --run-id {run_id}")
        raise typer.Exit(130) from None
    except (OSError, ValueError, AlreadyRunning, RateLimited, ServerDrop) as exc:
        raise _fail(exc) from exc


@app.command()
def run(
    live: bool = typer.Option(
        False, "--live", help="Really connect to the municipal servers (ask Demir first)."
    ),
    minutes: float = typer.Option(0, help="Stop after this long; 0 = until Ctrl+C."),
    samples_every: float = typer.Option(
        0, help="Save an annotated picture per camera this often, in seconds (local only)."
    ),
    preview: bool = typer.Option(False, help="Serve http://127.0.0.1:8090 (port in live.yaml)."),
    json_logs: bool = typer.Option(False, help="One JSON object per log line."),
    budget_id: str = typer.Option(
        "",
        help="Count this run in the live-minute ledger and apply the recorder's limits: weekdays "
        "09:00-17:00 Istanbul, one camera and one connection, stop at the first drop, at most "
        "--max-session-min and the budget's remaining minutes (e.g. presentation-2026-12).",
    ),
    budget_min: float = typer.Option(120, help="Total live minutes of the budget."),
    max_session_min: float = typer.Option(45, help="Longest allowed session with --budget-id."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Live ingestion, detection and telemetry until Ctrl+C or a server-side problem."""
    from .cameras.registry import load_registry, load_streams
    from .cameras.state import CameraStates
    from .detect.detector import load_class_map, make_detector
    from .ingest.config import LiveSettings, select_sources
    from .pipeline import Pipeline, Samples
    from .probe.store import AlreadyRunning, single_instance
    from .roi.models import load_rois
    from .telemetry.sinks import JsonlSink, MqttSettings, MqttSink, Sinks, StdoutSink

    if json_logs:
        use_json_logs()
    ledger = None
    try:
        settings = LiveSettings.load(config)
        if budget_id:
            from .flow.guard import Ledger

            # The recorder's limits (task limits): only the persistent stream, one connection,
            # and the first counted drop stops everything.
            settings.selection.ids, settings.selection.tags = list(settings.stream_ids[:1]), []
            settings.stream_ids = settings.stream_ids[:1]
            settings.gate.max_connections = 1
            settings.gate.stop_same_camera = 1
            settings.gate.stop_cameras = 1
            ledger = Ledger(paths.LIVE_LEDGER, budget_id, budget_min)
            typer.echo(f"budget '{budget_id}': {ledger.used_min():.1f} of {budget_min:g} min used")
        registry = load_registry(paths.REGISTRY)
        sources = select_sources(registry, load_streams(paths.STREAMS_LOCAL), settings)
        mqtt = MqttSettings.from_env() if settings.sinks.mqtt else None
        for s in sources:
            typer.echo(f"{s.mode:8} {s.hz:g} Hz  {', '.join(s.camera_ids)}")
        typer.echo(
            f"model {settings.model.kind} {settings.model.weights} on {settings.model.device}"
        )
        if mqtt:
            typer.echo(f"mqtt {mqtt.host}:{mqtt.port} prefix {mqtt.topic_prefix}")
        rois = load_rois(paths.ROI)
        for camera_id in sorted(rois.keys() & {s.id for s in sources}):
            typer.echo(
                f"lanes of {camera_id}: {', '.join(lane.id for lane in rois[camera_id].lanes)}"
            )
        if not live:
            typer.echo("configuration is valid; nothing was contacted (add --live to connect)")
            return
        if ledger is not None:
            from .flow.guard import plan_minutes
            from .flow.recorder import now_utc

            allowed, why = plan_minutes(now_utc(), minutes or max_session_min, max_session_min,
                                        ledger)  # fmt: skip
            if why:
                raise ValueError(why)
            minutes = allowed
            typer.echo(f"live for at most {minutes:.1f} min (ledger, window, session limit)")
        classes = load_class_map(settings.model, paths.CLASS_MAP)
        detector = make_detector(settings.model, classes, paths.MODELS)
        sinks = [
            *([JsonlSink(paths.TELEMETRY)] if settings.sinks.jsonl else []),
            *([StdoutSink()] if settings.sinks.stdout else []),
            *([MqttSink(mqtt)] if mqtt else []),
        ]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        samples = Samples(paths.ANNOTATED / today, samples_every) if samples_every else None
        # The probe's lock: both together would open more connections than allowed.
        t0 = datetime.now(timezone.utc)
        pipeline = None
        try:
            with single_instance(paths.PROBE_RAW / ".lock"):
                pipeline = Pipeline(
                    sources,
                    settings,
                    registry,
                    classes,
                    detector,
                    Sinks(sinks),
                    states=CameraStates.load(paths.CAMERA_STATE),
                    on_state=lambda states: states.save(paths.CAMERA_STATE),
                    samples=samples,
                    drop_log=paths.DROP_LOG,
                    rois=rois,
                )
                asyncio.run(_until_signal(pipeline, minutes * 60, preview=preview))
        finally:
            if ledger is not None:  # every live minute counts, also after an error
                used = (datetime.now(timezone.utc) - t0).total_seconds() / 60
                guard = pipeline.summary().get("stopped_by_guard") if pipeline else "did not start"
                entry = {
                    "session": f"run_{t0:%Y%m%dT%H%MZ}",
                    "minutes": round(used, 2),
                    "started_at": t0.isoformat(timespec="seconds"),
                    "stop_reason": guard,
                }
                ledger.add(entry)
                typer.echo(f"ledger: {used:.1f} min added to '{budget_id}'")
        summary = pipeline.summary()
        stamp = pipeline.started_at.strftime("%Y%m%dT%H%M%SZ")
        out = paths.TELEMETRY / f"run_{stamp}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        typer.echo(json.dumps(summary, indent=2, ensure_ascii=False))
        typer.echo(f"wrote {out}")
        if samples:
            typer.echo(f"{len(samples.saved)} annotated pictures in {samples.directory}")
        if summary["stopped_by_guard"]:
            raise RuntimeError(f"stopped: {summary['stopped_by_guard']}")
    except (OSError, ValueError, AlreadyRunning, RuntimeError) as exc:
        raise _fail(exc) from exc


async def _until_signal(
    runner,
    seconds: float = 0,
    preview: bool = False,
    shutdown_s: float | None = None,
    dump_to=None,
) -> None:
    """runner.run(stop) until SIGINT/SIGTERM or, if given, `seconds` of wall-clock time.
    After the stop, shutting down may take `shutdown_s` (60 s); then the process dumps its
    stacks (to `dump_to`, default stderr) and exits with code 1."""
    from .timing import SHUTDOWN_TIMEOUT_S, StopWithLimit, cancel_and_wait, stop_after

    server = None
    if preview:
        from .preview.server import Preview

        if hasattr(runner, "fleet"):
            from .preview.fleet import FleetPreview as Preview
        server = Preview(runner, runner.settings.preview)
        await server.start()
        typer.echo(f"preview: http://127.0.0.1:{server.port}")
    stop = StopWithLimit(shutdown_s or SHUTDOWN_TIMEOUT_S, dump_to)
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(number, stop.set)
        except NotImplementedError:  # Windows: Ctrl+C raises KeyboardInterrupt instead
            pass
    helpers = []
    if seconds:
        helpers.append(asyncio.create_task(stop_after(seconds, stop)))
    try:
        await runner.run(stop)
    finally:
        stop.set()  # an error in run() also counts as a shutdown
        if server:
            await server.stop()
        await cancel_and_wait(helpers)
        stop.disarm()


@app.command()
def record(
    live: bool = typer.Option(False, "--live", help="Really connect to the municipal servers."),
    every: float = typer.Option(30, help="Seconds between two saved pictures of one camera."),
    minutes: float = typer.Option(0, help="Stop after this long; 0 = until Ctrl+C."),
    blur_plates_faces: bool = typer.Option(
        False, help="Blur number plates and faces before saving (interface only so far)."
    ),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Save pictures of the selected cameras at a low rate, for a fine-tuning dataset."""
    from .cameras.registry import load_registry, load_streams
    from .cameras.state import CameraStates
    from .ingest.config import LiveSettings, select_sources
    from .ingest.supervisor import Supervisor
    from .probe.store import AlreadyRunning, single_instance
    from .record.recorder import Recorder, make_anonymizer

    try:
        if every < 5:
            raise ValueError("--every must be at least 5 s: this is a dataset, not a video")
        settings = LiveSettings.load(config)
        sources = select_sources(
            load_registry(paths.REGISTRY), load_streams(paths.STREAMS_LOCAL), settings
        )
        anonymizer = make_anonymizer(blur_plates_faces)
        for s in sources:
            typer.echo(f"{s.mode:8} every {every:g} s  {', '.join(s.camera_ids)}")
        typer.echo(f"to {paths.FRAMES} (local only), blur: {anonymizer.name}")
        if not live:
            typer.echo("configuration is valid; nothing was contacted (add --live to connect)")
            return
        with single_instance(paths.PROBE_RAW / ".lock"):
            supervisor = Supervisor(
                sources,
                settings,
                states=CameraStates.load(paths.CAMERA_STATE),
                on_state=lambda states: states.save(paths.CAMERA_STATE),
                drop_log=paths.DROP_LOG,
            )
            recorder = Recorder(supervisor.frames, sources, paths.FRAMES, every, anonymizer)
            asyncio.run(_until_signal(_Recording(supervisor, recorder), minutes * 60))
        typer.echo(f"saved {recorder.saved} pictures")
        if supervisor.gate.trip_reason:
            raise RuntimeError(f"stopped: {supervisor.gate.trip_reason}")
    except (OSError, ValueError, AlreadyRunning, RuntimeError, NotImplementedError) as exc:
        raise _fail(exc) from exc


class _Recording:
    def __init__(self, supervisor, recorder) -> None:
        self.supervisor, self.recorder = supervisor, recorder
        self.settings = supervisor.settings

    async def run(self, stop: asyncio.Event) -> None:
        task = asyncio.create_task(self.recorder.run())
        try:
            await self.supervisor.run(stop)
        finally:
            from .timing import cancel_and_wait

            await cancel_and_wait([task])


# ---- flow counting (docs/flow_counting.md) --------------------------------------------------
@app.command("record-flows")
def record_flows(
    live: bool = typer.Option(False, "--live", help="Really connect to the municipal server."),
    session: str = typer.Option(..., help="Session name, e.g. morning, midday, afternoon."),
    minutes: float = typer.Option(45, help="Length; clipped to the limits below and 17:00."),
    hz: float = typer.Option(8.0, min=1, max=12, help="Pictures analysed and saved per second."),
    camera: str = typer.Option("tekel-meydani", help="The persistent-stream camera."),
    budget_id: str = typer.Option("presentation-2026-12", help="Live-minute budget (ledger)."),
    budget_min: float = typer.Option(120, help="Total live minutes of this budget."),
    max_session_min: float = typer.Option(45, help="Longest allowed session."),
    wait: bool = typer.Option(False, help="Wait for the live window to open instead of failing."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Record one camera's pictures at 6-10 Hz for flow counting, within the live limits:
    weekdays 09:00-17:00 Istanbul time, one connection, at most `max_session_min` per session
    and `budget_min` in total (ledger), stop at the first server-side drop that is not a
    session rotation, and on HTTP 403/429."""
    import time as _time

    from .cameras.registry import load_registry, load_streams
    from .cameras.state import CameraStates
    from .flow.guard import Ledger, next_opening, plan_minutes, window_reason
    from .flow.recorder import FlowRecording, FrameWriter, now_utc, write_session
    from .ingest.config import LiveSettings, select_sources
    from .ingest.supervisor import Supervisor
    from .probe.store import AlreadyRunning, single_instance

    try:
        settings = LiveSettings.load(config)
        settings.selection.ids, settings.selection.tags = [camera], []
        settings.stream_ids = [camera]
        # One connection, and the first counted drop stops everything (task limits).
        settings.gate.max_connections = 1
        settings.gate.stop_same_camera = 1
        settings.gate.stop_cameras = 1
        sources = select_sources(
            load_registry(paths.REGISTRY), load_streams(paths.STREAMS_LOCAL), settings
        )
        # ASSUMPTION: decoding more of the ~12 pictures/s the server sends anyway does not add
        # load on the server; only the number of connections does.
        sources = [s.model_copy(update={"hz": hz}) for s in sources]
        ledger = Ledger(paths.LIVE_LEDGER, budget_id, budget_min)
        typer.echo(
            f"{camera}: stream, {hz:g} pictures/s; budget '{budget_id}': "
            f"{ledger.used_min():.1f} of {budget_min:g} min used"
        )
        if not live:
            why = window_reason(now_utc())
            typer.echo(f"live window: {'open' if why is None else why}")
            typer.echo("configuration is valid; nothing was contacted (add --live to connect)")
            return
        if wait and window_reason(now_utc()):
            opens = next_opening(now_utc())
            typer.echo(f"waiting for the live window: {opens:%Y-%m-%d %H:%M} Istanbul time")
            while window_reason(now_utc()):
                _time.sleep(20)
        allowed, why = plan_minutes(now_utc(), minutes, max_session_min, ledger)
        if why:
            raise ValueError(why)
        stamp = now_utc().strftime("%Y%m%dT%H%MZ")
        directory = paths.FLOW_SESSIONS / f"{stamp}_{session}"
        directory.mkdir(parents=True, exist_ok=False)
        started = now_utc()
        write_session(directory, {
            "camera_id": camera, "session": session, "hz": hz, "planned_min": round(allowed, 2),
            "started_at": started.isoformat(timespec="seconds"), "budget_id": budget_id,
            "note": "pictures show people and plates; stream licence unconfirmed; never share",
        })  # fmt: skip
        typer.echo(f"recording {allowed:.1f} min to {directory} (local only)")
        writer = FrameWriter(directory)
        t0 = _time.time()
        recording = None
        try:
            with single_instance(paths.PROBE_RAW / ".lock"):
                supervisor = Supervisor(
                    sources,
                    settings,
                    states=CameraStates.load(paths.CAMERA_STATE),
                    on_state=lambda states: states.save(paths.CAMERA_STATE),
                    drop_log=paths.DROP_LOG,
                )
                recording = FlowRecording(supervisor, writer, camera)
                asyncio.run(_until_signal(recording, allowed * 60))
        finally:
            used = round((_time.time() - t0) / 60, 2)
            writer.close()
            reason = recording.stop_reason if recording else "did not start"
            ledger.add({"session": directory.name, "started_at": started.isoformat(
                timespec="seconds"), "minutes": used, "stop_reason": reason})  # fmt: skip
            write_session(directory, {
                "ended_at": now_utc().isoformat(timespec="seconds"), "minutes": used,
                "pictures": writer.saved, "dropped_writes": writer.dropped,
                "stop_reason": reason,
                "connections": recording._task().connections if recording else 0,
                "drops_logged": recording.supervisor.drops if recording else 0,
            })  # fmt: skip
            typer.echo(f"saved {writer.saved} pictures in {used:.1f} min; stop: {reason or 'end'}")
        if recording and recording.stop_reason:
            typer.echo(f"stopped: {recording.stop_reason}", err=True)
            raise typer.Exit(GUARD_EXIT)
    except (OSError, ValueError, AlreadyRunning) as exc:
        raise _fail(exc) from exc


@app.command("record-plan")
def record_plan(
    plan: Annotated[Path, typer.Argument(help="YAML with `slots` (docs/flow_counting.md).")],
    log_dir: Annotated[Path, typer.Option(help="Status, log and stop flag.")] = paths.TELEMETRY
    / "schedule",
    dry_run: bool = typer.Option(False, help="Check the plan and print it; contacts nothing."),
    detach: bool = typer.Option(False, help="Run in the background, independent of the shell."),
) -> None:
    """Run live sessions unattended at their planned times (one after the other)."""
    import os
    import shutil
    import subprocess
    import sys

    from .flow.schedule import Scheduler, load_plan
    from .probe.store import AlreadyRunning, single_instance

    try:
        slots = load_plan(plan)
        for s in slots:
            typer.echo(f"{s.start:%Y-%m-%d %H:%M}-{s.end:%H:%M} {s.name}: {' '.join(s.command)}")
        if dry_run:
            return
        log_dir.mkdir(parents=True, exist_ok=True)
        if detach:
            args = [sys.executable, "-m", "corridor_edge", "record-plan", str(plan.resolve()),
                    "--log-dir", str(log_dir.resolve())]  # fmt: skip
            if shutil.which("caffeinate"):
                args = ["caffeinate", "-i", *args]
            with (log_dir / "schedule.log").open("ab") as out:
                child = subprocess.Popen(
                    args, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True
                )
            (log_dir / "schedule.pid").write_text(f"{child.pid}\n", "utf-8")
            typer.echo(f"started in the background (pid {child.pid}); status: {log_dir}")
            return

        def run(command: list[str]) -> int:
            return subprocess.run(
                [sys.executable, "-m", "corridor_edge", *command], env=os.environ.copy()
            ).returncode

        with single_instance(log_dir / ".lock"):
            code = Scheduler(slots, run, log_dir / "status.json", log_dir / "STOPPED").run()
        if code:
            raise typer.Exit(code)
    except (OSError, ValueError, KeyError, AlreadyRunning) as exc:
        raise _fail(exc) from exc


@app.command("flows")
def flows(
    session_dir: Annotated[Path, typer.Argument(help="A folder written by record-flows.")],
    camera: str = typer.Option("tekel-meydani"),
    device: str = typer.Option("", help="Override model.device (cpu, mps, cuda)."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Track and count a recorded session offline: flows per lane and class in 1- and 5-min
    bins, crossings and a summary, written into the session folder."""
    from .detect.detector import load_class_map, make_detector
    from .flow.offline import run_offline
    from .ingest.config import LiveSettings
    from .roi.models import Roi

    try:
        settings = LiveSettings.load(config)
        model = settings.offline_model or settings.model
        if device:
            model.device = device
        roi = Roi.load(paths.ROI / f"{camera}.yaml")
        detector = make_detector(model, load_class_map(model, paths.CLASS_MAP), paths.MODELS)
        summary = run_offline(session_dir, roi, detector)
        typer.echo(json.dumps(summary, indent=2, ensure_ascii=False))
    except (OSError, ValueError, RuntimeError) as exc:
        raise _fail(exc) from exc


@app.command()
def snapshot(
    camera_id: str,
    live: bool = typer.Option(
        False, "--live", help="Really connect (one connection, one picture)."
    ),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Save one full-size picture of a camera to data/raw/izum_snapshots/ (local only)."""
    from .cameras.registry import load_registry, load_streams, unique_streams
    from .ingest.config import LiveSettings
    from .ingest.snapshot import grab
    from .probe.store import AlreadyRunning, single_instance

    try:
        settings = LiveSettings.load(config)
        cameras = [c for c in load_registry(paths.REGISTRY).cameras if c.id == camera_id]
        if not cameras:
            raise ValueError(f"unknown camera id {camera_id}")
        found = unique_streams(cameras, load_streams(paths.STREAMS_LOCAL))
        if not found:
            raise ValueError(f"{camera_id} has no stream URL")
        if not live:
            typer.echo("nothing was contacted (add --live to connect)")
            return
        with single_instance(paths.PROBE_RAW / ".lock"):
            jpeg, image = asyncio.run(grab(found[0][0], settings.stream, settings.min_height))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = paths.SNAPSHOTS / camera_id / f"{stamp}.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(jpeg)
        typer.echo(f"{image.shape[1]}x{image.shape[0]} picture")
        typer.echo(f"saved: {out}")
    except (OSError, ValueError, AlreadyRunning, RuntimeError) as exc:
        raise _fail(exc) from exc


@app.command("roi-tool")
def roi_tool(
    camera_id: str,
    image: str = typer.Option(..., help="A picture of this camera, e.g. a daytime snapshot."),
    drawn_on: str = typer.Option(..., help="Which picture, e.g. 'snapshot 2026-12-12 11:40'."),
    drawn_by: str = typer.Option("Demir"),
) -> None:
    """Draw lanes, stop line and measuring points; writes configs/roi/<camera_id>.yaml."""
    from datetime import date

    import cv2
    from pydantic import ValidationError

    from .cameras.registry import load_registry
    from .roi.models import APPROACH, Homography, Lane, Roi, kerb_lane_ids, lane_warnings
    from .roi.tool import HELP, edit

    camera = load_registry(paths.REGISTRY).by_id().get(camera_id)
    if camera is None:
        raise _fail(ValueError(f"unknown camera id {camera_id}"))
    picture = cv2.imread(image)
    if picture is None:
        raise _fail(ValueError(f"cannot read {image}"))
    typer.echo(HELP)
    known = _lane_map_ids(camera.intersection.id if camera.intersection else None)
    if known:
        typer.echo(f"lane ids in lane_map.json for {camera.intersection.id}: {', '.join(known)}")
    editor = edit(picture, f"roi-tool {camera_id}")
    if editor is None:
        typer.echo("nothing saved")
        return
    lanes: list[Lane] = []
    for k, polygon in enumerate(editor.lanes, 1):
        typer.echo(f"lane {k} of {len(editor.lanes)} (its number is drawn in the window):")
        while True:
            approach = typer.prompt(
                "  approach: side the traffic comes from (north, north_east, ..., north_west; "
                "_2 for a second arm; TBD)",
                default="TBD",
            ).strip()
            if re.match(APPROACH, approach):
                break
            typer.echo("  not a compass approach")
        n = 1 + sum(lane.approach == approach for lane in lanes)
        default_id = f"{approach}_{n}" if approach != "TBD" else f"L{k}"
        while True:
            try:
                lane = Lane(
                    id=typer.prompt("  lane id (n = 1 at the kerb)", default=default_id).strip(),
                    approach=approach,
                    direction=typer.prompt(
                        "  direction (straight, left, right, straight_left, straight_right, TBD)",
                        default="TBD",
                    ).strip(),
                    description=typer.prompt("  description (free text)", default="").strip(),
                    polygon=polygon,
                )
                break
            except ValidationError as exc:
                typer.echo(f"  {exc.errors()[0]['loc'][0]}: {exc.errors()[0]['msg']}")
        if lane.id in kerb_lane_ids([lane]):
            typer.echo(f"  -> {lane.id} is the kerb lane of {approach}")
        if known and lane.id not in known:
            typer.echo(f"  ! {lane.id} is not in lane_map.json ({', '.join(known)})")
        lanes.append(lane)
    kerb = kerb_lane_ids(lanes)
    typer.echo("lanes:")
    for k, lane in enumerate(lanes, 1):
        typer.echo(f"  {k}: {lane.id} {lane.approach}{'  kerb' if lane.id in kerb else ''}")
    for warning in lane_warnings(lanes, known):
        typer.echo(f"  ! {warning}")
    homography = None
    if len(editor.homography) == 4:
        typer.echo("ground position of each measuring point in metres, as 'x y' (any origin):")
        ground = []
        for k, point in enumerate(editor.homography, 1):
            x, y = typer.prompt(f"  point M{k} at pixel {tuple(map(int, point))}").split()
            ground.append((float(x), float(y)))
        homography = Homography(image=editor.homography, ground_m=ground)
    try:
        roi = Roi(
            camera_id=camera_id,
            image_size=(picture.shape[1], picture.shape[0]),
            drawn_on=drawn_on,
            drawn_by=drawn_by,
            drawn_at=date.today(),
            lanes=lanes,
            stop_line=editor.stop_line if len(editor.stop_line) == 2 else None,
            homography=homography,
        )
    except ValidationError as exc:
        raise _fail(ValueError(str(exc))) from exc
    path = paths.ROI / f"{camera_id}.yaml"
    roi.save(path)
    typer.echo(f"wrote {path}")
    typer.echo(
        f"check it: .venv/bin/python -m corridor_edge roi-render {camera_id} --image {image!r}"
    )


def _lane_map_ids(intersection_id: str | None) -> list[str]:
    path = paths.REPO / "shared" / "contracts" / "registry" / "lane_map.json"
    if not intersection_id or not path.exists():
        return []
    return sorted(json.loads(path.read_text("utf-8"))["intersections"].get(intersection_id, {}))


@app.command("roi-render")
def roi_render(
    camera_id: str,
    image: str = typer.Option(..., help="The picture to draw on, e.g. the snapshot."),
    out: str = typer.Option("", help="PNG to write; default: next to the picture, *_roi.png."),
) -> None:
    """Draw configs/roi/<camera_id>.yaml over a picture and save it as PNG, to check it."""
    import cv2

    from .roi.models import Roi
    from .roi.render import render

    try:
        roi = Roi.load(paths.ROI / f"{camera_id}.yaml")
        picture = cv2.imread(image)
        if picture is None:
            raise ValueError(f"cannot read {image}")
        target = Path(out) if out else Path(image).with_name(Path(image).stem + "_roi.png")
        if not cv2.imwrite(str(target), render(picture, roi)):
            raise OSError(f"cannot write {target}")
    except (OSError, ValueError) as exc:
        raise _fail(exc) from exc
    typer.echo(f"wrote {target}")


@app.command("probe-summary")
def probe_summary(run_id: str = typer.Option(..., help="Run to summarise, finished or not.")):
    """Write summary_<run-id>.md and .csv from the raw results."""
    from .cameras.registry import load_registry
    from .probe.store import RunStore
    from .probe.summary import write_summary

    try:
        store = RunStore(paths.PROBE_RAW / run_id).load()
        for path in write_summary(load_registry(paths.REGISTRY), store, paths.PROBE_REPORTS):
            typer.echo(f"wrote {path}")
    except (OSError, ValueError) as exc:
        raise _fail(exc) from exc


# ---- camera fleet (docs/decisions/0007-camera-fleet.md) --------------------------------------
def _fleet_inputs(config: Path):
    from .cameras.registry import load_registry, load_streams
    from .fleet.plan import load_plan
    from .fleet.sources import check_budget, fleet_sources
    from .ingest.config import LiveSettings

    settings = LiveSettings.load(config)
    why = check_budget(settings.gate.max_connections, paths.PROBE_REPORTS)
    registry = load_registry(paths.REGISTRY)
    plan = load_plan(paths.FLEET_PLAN)
    sources = fleet_sources(registry, load_streams(paths.STREAMS_LOCAL), plan, settings)
    return settings, registry, plan, sources, why


@app.command("fleet-plan")
def fleet_plan(
    check: bool = typer.Option(False, help="Fail if configs/fleet_plan.yaml is out of date."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Mode, priority tier and expected refresh interval of every camera -> fleet_plan.yaml."""
    from .cameras.mapping import PilotArea
    from .cameras.registry import load_registry
    from .cameras.review import Reviews, apply_reviews
    from .fleet.plan import build_plan, load_junctions, probe_evidence, render_plan
    from .ingest.config import LiveSettings

    try:
        settings = LiveSettings.load(config)
        registry = apply_reviews(load_registry(paths.REGISTRY), Reviews.load(paths.CAMERA_REVIEW))
        area = PilotArea.load(paths.INTERSECTIONS)
        plan = build_plan(
            registry,
            settings.fleet,
            settings.gate.max_connections,
            [(p.lat, p.lon) for p in area.pilots],
            load_junctions(paths.OSM_JUNCTIONS),
            probe_evidence(paths.PROBE_REPORTS),
        )
    except (OSError, ValueError) as exc:
        raise _fail(exc) from exc
    text = render_plan(plan)
    if check:
        if not paths.FLEET_PLAN.exists() or paths.FLEET_PLAN.read_text("utf-8") != text:
            raise _fail(ValueError("configs/fleet_plan.yaml is out of date: run fleet-plan"))
        typer.echo("configs/fleet_plan.yaml is up to date")
        return
    paths.FLEET_PLAN.write_text(text, encoding="utf-8", newline="\n")
    from collections import Counter

    modes = Counter(e.mode for e in plan.entries)
    tiers = Counter(e.tier for e in plan.entries if e.mode != "disabled")
    typer.echo(f"wrote {paths.FLEET_PLAN} ({dict(modes)}, tiers {dict(sorted(tiers.items()))})")


@app.command("fleet")
def fleet_command(
    live: bool = typer.Option(
        False, "--live", help="Really connect to the municipal servers (ask Demir first)."
    ),
    minutes: float = typer.Option(0, help="Stop after this long; 0 = until Ctrl+C."),
    preview: bool = typer.Option(False, help="Serve the fleet grid on http://127.0.0.1:8090."),
    samples_every: float = typer.Option(
        0, help="Save an annotated picture per camera this often, in seconds (local only)."
    ),
    json_logs: bool = typer.Option(False, help="One JSON object per log line."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Every usable camera behind one connection budget: snapshots plus persistent streams."""
    import statistics

    from .cameras.state import CameraStates
    from .detect.detector import load_class_map, make_detector
    from .fleet.killswitch import KillSwitch
    from .fleet.pipeline import FleetPipeline
    from .pipeline import Samples
    from .probe.store import AlreadyRunning, single_instance
    from .roi.models import load_rois
    from .telemetry.sinks import JsonlSink, MqttSettings, MqttSink, Sinks, StdoutSink

    if json_logs:
        use_json_logs()
    try:
        settings, registry, plan, sources, why = _fleet_inputs(config)
        mqtt = MqttSettings.from_env() if settings.sinks.mqtt else None
        streams = [s for s in sources if s.mode == "stream"]
        typer.echo(
            f"{len(sources)} unique streams: {len(streams)} persistent "
            f"({', '.join(s.id for s in streams) or '-'}), {len(sources) - len(streams)} snapshot"
        )
        typer.echo(why)
        planned = [e.expected_interval_s for e in plan.entries if e.mode == "snapshot"]
        planned = [v for v in planned if v < settings.fleet.reprobe_every_s]
        if planned:
            typer.echo(
                f"planned snapshot refresh at budget {plan.budget}: median "
                f"{statistics.median(planned):.0f} s, {min(planned):.0f}-{max(planned):.0f} s"
            )
        if mqtt:
            typer.echo(f"mqtt {mqtt.host}:{mqtt.port} prefix {mqtt.topic_prefix}")
        kill = KillSwitch(paths.REPO / settings.fleet.kill_file, settings.fleet.kill_poll_s)
        typer.echo(f"kill switch: touch {kill.path} (or kill -USR1 <pid>)")
        if not live:
            typer.echo("configuration is valid; nothing was contacted (add --live to connect)")
            return
        kill.check_clear()
        classes = load_class_map(settings.model, paths.CLASS_MAP)
        detector = make_detector(settings.model, classes, paths.MODELS)
        sinks = [
            *([JsonlSink(paths.TELEMETRY)] if settings.sinks.jsonl else []),
            *([StdoutSink()] if settings.sinks.stdout else []),
            *([MqttSink(mqtt)] if mqtt else []),
        ]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        samples = Samples(paths.ANNOTATED / today, samples_every) if samples_every else None
        with single_instance(paths.PROBE_RAW / ".lock"):
            pipeline = FleetPipeline(
                sources,
                settings,
                plan,
                registry,
                classes,
                detector,
                Sinks(sinks),
                states=CameraStates.load(paths.CAMERA_STATE),
                on_state=lambda states: states.save(paths.CAMERA_STATE),
                drop_log=paths.DROP_LOG,
                rois=load_rois(paths.ROI),
                kill=kill,
                samples=samples,
            )
            asyncio.run(_until_signal(pipeline, minutes * 60, preview=preview))
        summary = pipeline.summary()
        stamp = pipeline.started_at.strftime("%Y%m%dT%H%M%SZ")
        out = paths.TELEMETRY / f"fleet_{stamp}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        typer.echo(json.dumps({k: v for k, v in summary.items() if k != "fleet"}, indent=2))
        typer.echo(f"wrote {out}")
        if summary["stopped_by_guard"]:
            raise RuntimeError(f"stopped: {summary['stopped_by_guard']}")
    except (OSError, ValueError, AlreadyRunning, RuntimeError) as exc:
        raise _fail(exc) from exc


@app.command("fleet-kill")
def fleet_kill(
    clear: bool = typer.Option(False, "--clear", help="Remove the flag (allow a new run)."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Kill switch: every fleet, ramp or snapshot run closes all connections within 2 s."""
    from .fleet.killswitch import clear_flag, set_flag
    from .ingest.config import LiveSettings

    flag = paths.REPO / LiveSettings.load(config).fleet.kill_file
    if clear:
        typer.echo(f"removed {flag}" if clear_flag(flag) else "no kill flag was set")
        return
    set_flag(flag)
    typer.echo(f"kill flag set: {flag}; remove it with `fleet-kill --clear` before a new run")


@app.command("fleet-snapshots")
def fleet_snapshots(
    live: bool = typer.Option(False, "--live", help="Really connect (one camera at a time)."),
    any_time: bool = typer.Option(False, help="Also outside 09:00-16:00 (lanes need daylight)."),
    ids: str = typer.Option("", help="Only these cameras (comma-separated)."),
    frames: int = typer.Option(1, min=1, max=5, help="Pictures kept per camera, 1 s apart."),
    budget_id: str = typer.Option("", help="Charge the live minutes to this ledger budget."),
    budget_min: float = typer.Option(120, help="Total live minutes of that budget."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """One daytime picture per enabled camera to data/raw/izum_snapshots/ (local only), for
    drawing lanes with roi-tool. Same budget, pauses and guards as the fleet. With --budget-id
    also the live window and the ledger of `record-flows`."""
    import time as _time

    from .cameras.state import CameraStates
    from .fleet.capture import capture_all, daylight_now
    from .fleet.killswitch import KillSwitch
    from .flow.guard import Ledger, plan_minutes
    from .flow.recorder import now_utc
    from .probe.store import AlreadyRunning, single_instance

    try:
        settings, registry, plan, sources, why = _fleet_inputs(config)
        if ids:
            wanted = [i.strip() for i in ids.split(",") if i.strip()]
            sources = [s for s in sources if s.id in wanted or set(s.camera_ids) & set(wanted)]
            found = {i for s in sources for i in (s.id, *s.camera_ids)}
            if missing := [i for i in wanted if i not in found]:
                typer.echo(f"no stream for: {', '.join(missing)}")
        typer.echo(f"{len(sources)} cameras, {frames} picture(s) each; {why}")
        if not live:
            typer.echo("nothing was contacted (add --live to connect)")
            return
        if not any_time and not daylight_now():
            raise ValueError("outside 09:00-16:00 Izmir time: lanes need daylight (--any-time)")
        kill = KillSwitch(paths.REPO / settings.fleet.kill_file, settings.fleet.kill_poll_s)
        kill.check_clear()
        ledger = None
        if budget_id:
            ledger = Ledger(paths.LIVE_LEDGER, budget_id, budget_min)
            _, refused = plan_minutes(now_utc(), 45, 45, ledger)
            if refused:
                raise ValueError(refused)
        started, t0, stopped = now_utc(), _time.time(), "did not finish"
        try:
            with single_instance(paths.PROBE_RAW / ".lock"):
                saved, stopped = asyncio.run(
                    capture_all(
                        sources,
                        settings,
                        plan,
                        paths.SNAPSHOTS,
                        CameraStates.load(paths.CAMERA_STATE),
                        lambda states: states.save(paths.CAMERA_STATE),
                        paths.DROP_LOG,
                        kill,
                        frames=frames,
                    )
                )
        finally:
            if ledger:
                ledger.add({"session": "snapshots", "minutes": round((_time.time() - t0) / 60, 2),
                            "started_at": started.isoformat(timespec="seconds"),
                            "stop_reason": stopped})  # fmt: skip
        for camera_id, path in sorted(saved.items()):
            typer.echo(
                f".venv/bin/python -m corridor_edge roi-tool {camera_id} --image {str(path)!r} "
                f'--drawn-on "snapshot {path.stem}"'
            )
        typer.echo(f"{len(saved)} of {len(sources)} cameras saved (local only)")
        if stopped:
            typer.echo(f"stopped: {stopped}", err=True)
            raise typer.Exit(GUARD_EXIT)
    except (OSError, ValueError, AlreadyRunning) as exc:
        raise _fail(exc) from exc


@probe_app.command("ramp")
def probe_ramp(
    live: bool = typer.Option(False, "--live", help="Really connect (ask Demir first)."),
    ceiling: int = typer.Option(3, min=1, max=3, help="Never more connections than this."),
    clean_minutes: float = typer.Option(3.0, min=0.1, help="Clean minutes per level."),
    pause_s: float = typer.Option(30.0, min=0, help="Pause between two levels."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Ramp test: 1, 2, ... concurrent streams, each level after N clean minutes; stops at the
    first server-side drop that is not a session rotation. Never runs by itself."""
    from .cameras.registry import load_registry, load_streams
    from .fleet.killswitch import KillSwitch
    from .fleet.plan import load_plan
    from .fleet.ramp import ramp, write_report
    from .fleet.sources import fleet_sources
    from .ingest.config import LiveSettings
    from .probe.store import AlreadyRunning, single_instance

    try:
        settings = LiveSettings.load(config)
        plan = load_plan(paths.FLEET_PLAN)
        sources = fleet_sources(
            load_registry(paths.REGISTRY), load_streams(paths.STREAMS_LOCAL), plan, settings
        )
        candidates = ramp_candidates(sources, plan, settings.fleet.reference_id)
        minutes = ceiling * clean_minutes + (ceiling - 1) * pause_s / 60
        typer.echo(
            f"ramp 1..{ceiling} connections, {clean_minutes:g} clean min each, at most "
            f"{minutes:.1f} min; cameras in order: {', '.join(s.id for s in candidates[:ceiling])}"
        )
        if minutes > 15:
            raise ValueError("a live run may last 15 minutes at most: lower --clean-minutes")
        if not live:
            typer.echo("nothing was contacted (add --live to connect)")
            return
        kill = KillSwitch(paths.REPO / settings.fleet.kill_file, settings.fleet.kill_poll_s)
        kill.check_clear()
        with single_instance(paths.PROBE_RAW / ".lock"):
            state = asyncio.run(
                _ramp_until_signal(
                    ramp, candidates, settings, ceiling, clean_minutes, pause_s, kill
                )
            )
        settings_used = {"connect_gap_s": settings.gate.connect_gap_s, "pause_s": pause_s}
        for path in write_report(state, paths.PROBE_REPORTS, settings_used):
            typer.echo(f"wrote {path}")
        typer.echo(
            f"highest clean level {state.highest_clean}, recommended budget {state.recommended}"
        )
    except (OSError, ValueError, AlreadyRunning, RuntimeError) as exc:
        raise _fail(exc) from exc


def ramp_candidates(sources, plan, reference_id: str):
    """Known-good cameras, the reference first, then by tier and id."""
    entries = plan.by_id()
    good = [
        s
        for s in sources
        if s.id in entries and not entries[s.id].probation and entries[s.id].mode != "disabled"
    ]
    return sorted(good, key=lambda s: (s.id != reference_id, entries[s.id].tier, s.id))


async def _ramp_until_signal(ramp, candidates, settings, ceiling, clean_minutes, pause_s, kill):
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(number, stop.set)
        except NotImplementedError:
            pass
    remove = kill.install_signal()
    try:
        return await ramp(
            candidates, settings, ceiling, clean_minutes, pause_s, kill, paths.DROP_LOG, stop
        )
    finally:
        remove()
