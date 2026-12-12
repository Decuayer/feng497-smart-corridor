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
    preview: bool = typer.Option(False, help="Serve http://127.0.0.1:8090 (port in live.yaml)."),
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
    from .roi.models import load_rois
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
        rois = load_rois(paths.ROI)
        for camera_id in sorted(rois.keys() & {s.id for s in sources}):
            typer.echo(
                f"lanes of {camera_id}: {', '.join(lane.id for lane in rois[camera_id].lanes)}"
            )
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
                rois=rois,
            )
            asyncio.run(_until_signal(pipeline, minutes * 60, preview=preview))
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
    from .timing import SHUTDOWN_TIMEOUT_S, StopWithLimit, stop_after

    server = None
    if preview:
        from .preview.server import Preview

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
        for task in helpers:
            task.cancel()
        await asyncio.gather(*helpers, return_exceptions=True)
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
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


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
