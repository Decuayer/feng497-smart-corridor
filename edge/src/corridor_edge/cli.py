"""Command line: python -m corridor_edge <command>"""

import asyncio
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from . import check_opencv_install, paths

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
) -> None:
    """Camera workbook -> cameras.yaml (committed) and cameras.local.yaml (URLs, local only)."""
    from .cameras.importer import import_cameras
    from .cameras.mapping import PilotArea
    from .cameras.registry import save_registry, save_streams

    try:
        result = import_cameras(xlsx, PilotArea.load(intersections))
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
    repeat_every: str = typer.Option("", help="Repeat, e.g. 10m. Needs --duration."),
    duration: str = typer.Option("", help="Total time, e.g. 6h."),
    run_id: str = typer.Option("", help="Same id again = continue that run. Default: the time."),
    camera: Annotated[list[str] | None, typer.Option(help="Only these camera ids.")] = None,
    save_thumbnails: bool = typer.Option(False, help="Local pictures and a contact sheet."),
    config: Path = paths.PROBE_CONFIG,
) -> None:
    """Test every camera that has a stream URL, whatever its manual status says."""
    from .cameras.mapping import PilotArea
    from .cameras.registry import load_registry, load_streams, unique_streams
    from .probe.models import ProbeSettings
    from .probe.runner import RateLimited, ServerOutage, run_probe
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
        registry = load_registry(paths.REGISTRY)
        cameras = registry.cameras
        if camera:
            if unknown := set(camera) - set(registry.by_id()):
                raise ValueError(f"unknown camera ids: {sorted(unknown)}")
            cameras = [c for c in cameras if c.id in camera]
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

            asyncio.run(run_probe(streams, meta, store, settings, on_picture))
            for path in write_summary(registry, store, paths.PROBE_REPORTS):
                typer.echo(f"wrote {path}")
            if save_thumbnails:
                sheet = pictures / "contact_sheet.jpg"
                area = PilotArea.load(paths.INTERSECTIONS)
                count = contact_sheet(registry, area, pictures, sheet)
                typer.echo(f"wrote {sheet} ({count} cameras, local only)")
    except KeyboardInterrupt:
        typer.echo(f"stopped; continue with the same command and --run-id {run_id}")
        raise typer.Exit(130) from None
    except (OSError, ValueError, AlreadyRunning, RateLimited, ServerOutage) as exc:
        raise _fail(exc) from exc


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
