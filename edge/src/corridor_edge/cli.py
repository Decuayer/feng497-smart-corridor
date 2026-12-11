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


@app.command()
def probe(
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
    json_logs: bool = typer.Option(False, help="One JSON object per log line."),
    config: Path = paths.LIVE_CONFIG,
) -> None:
    """Live ingestion, detection and telemetry until Ctrl+C or a server-side problem."""
    from .cameras.registry import load_registry, load_streams
    from .cameras.state import CameraStates
    from .detect.classes import ClassMap
    from .detect.detector import make_detector
    from .ingest.config import LiveSettings, select_sources
    from .pipeline import Pipeline, Samples
    from .probe.store import AlreadyRunning, single_instance
    from .telemetry.sinks import JsonlSink, MqttSettings, MqttSink, Sinks, StdoutSink

    if json_logs:
        use_json_logs()
    try:
        settings = LiveSettings.load(config)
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
        if not live:
            typer.echo("configuration is valid; nothing was contacted (add --live to connect)")
            return
        classes = ClassMap.load(paths.CLASS_MAP)
        detector = make_detector(settings.model, classes, paths.MODELS)
        sinks = [
            *([JsonlSink(paths.TELEMETRY)] if settings.sinks.jsonl else []),
            *([StdoutSink()] if settings.sinks.stdout else []),
            *([MqttSink(mqtt)] if mqtt else []),
        ]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        samples = Samples(paths.ANNOTATED / today, samples_every) if samples_every else None
        # The probe's lock: both together would open more connections than allowed.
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
            )
            asyncio.run(_until_signal(pipeline, minutes * 60))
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


async def _until_signal(runner, seconds: float = 0) -> None:
    """runner.run(stop) until SIGINT/SIGTERM or, if given, `seconds`."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(number, stop.set)
        except NotImplementedError:  # Windows: Ctrl+C raises KeyboardInterrupt instead
            pass
    if seconds:
        loop.call_later(seconds, stop.set)
    await runner.run(stop)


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
