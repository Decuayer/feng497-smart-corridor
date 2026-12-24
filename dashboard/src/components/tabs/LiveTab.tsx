"use client";

import { useEffect, useState } from "react";
import { BriefingPanel } from "@/components/BriefingPanel";
import { CameraFleet } from "@/components/CameraFleet";
import { Card } from "@/components/Card";
import { ControlBar } from "@/components/ControlBar";
import { EmergencyPanel } from "@/components/EmergencyPanel";
import { EventLog } from "@/components/EventLog";
import { LiveCameras } from "@/components/LiveCameras";
import { LiveVsSimPanel } from "@/components/LiveVsSimPanel";
import { NetworkTiles } from "@/components/NetworkTiles";
import { ShadowPanel } from "@/components/ShadowPanel";
import { SignalPanel } from "@/components/SignalPanel";
import { StatusList } from "@/components/StatusList";
import { TwinMapCard } from "@/components/TwinMapCard";
import { defaultCamera } from "@/lib/cameras";
import { API_URL } from "@/lib/config";
import { activePreclears } from "@/lib/greenwave";
import { prettyId } from "@/lib/locations";
import type { CameraStream, TrafficStream } from "@/lib/streams";
import { loadTwinMap, type TwinMap } from "@/lib/twinMap";

/** The street sections of the twin, loaded once. */
export function useTwinMap(): TwinMap | null {
  const [twin, setTwin] = useState<TwinMap | null>(null);
  useEffect(() => {
    let live = true;
    loadTwinMap().then((m) => live && setTwin(m));
    return () => {
      live = false;
    };
  }, []);
  return twin;
}

/** The operator console: controls, map, shadow baseline, cameras, signals and events. */
export function LiveTab({ traffic, cams }: { traffic: TrafficStream; cams: CameraStream }) {
  const { views, emergencies, lights, signals, events, briefing, runtime, sim } = traffic;
  const twin = useTwinMap();
  const [picked, setPicked] = useState<string | null>(null);
  const [pickedCamera, setPickedCamera] = useState<string | null>(null);
  const [showCandidates, setShowCandidates] = useState(false);
  const [fitKey, setFitKey] = useState(0);
  const [link, setLink] = useState("");
  const selected = picked ?? views[0]?.intersection_id ?? null; // default: the first one

  const selView = views.find((v) => v.intersection_id === selected);
  const selCamera =
    cams.cameras.find((c) => c.view.camera_id === pickedCamera) ?? defaultCamera(cams.cameras);
  // The camera of the selected light, for the live-vs-simulation panel (the picked one first).
  const atSelected = cams.cameras.filter((c) => c.view.intersection?.id === selected);
  const selectedLightCamera =
    atSelected.find((c) => c === selCamera) ??
    atSelected.find((c) => c.view.observation?.lanes.some((l) => l.lane_map_id)) ?? // has lanes to pair
    atSelected[0];
  const pickCamera = (cameraId: string) => {
    setPickedCamera(cameraId);
    const at = cams.cameras.find((c) => c.view.camera_id === cameraId)?.view.intersection;
    if (at) setPicked(at.id);
  };

  return (
    <>
      <ControlBar
        runtime={runtime}
        sim={sim}
        events={events}
        emergencies={emergencies}
        twin={twin}
        link={link}
        onLink={setLink}
      />

      <NetworkTiles sim={sim} now={cams.now} emergencies={emergencies} />

      <div className="grid g-map g-top">
        <Card
          title="Digital twin (simulation)"
          sub="Level of service, queues, phases and spillback of every light in the running simulation; IZUM cameras (observability only) as camera icons. Click a street to choose it for an incident."
        >
          <div className="map-tools">
            <button className="btn btn-ghost" onClick={() => setFitKey((n) => n + 1)}>
              Show all cameras
            </button>
            <label>
              <input
                type="checkbox"
                checked={showCandidates}
                onChange={(e) => setShowCandidates(e.target.checked)}
              />{" "}
              Pilot candidates (proposal)
            </label>
          </div>
          <TwinMapCard
            views={views}
            lights={lights}
            emergencies={emergencies}
            onSelect={setPicked}
            cameras={cams.cameras}
            now={cams.now}
            selectedCamera={selCamera?.view.camera_id ?? null}
            onSelectCamera={pickCamera}
            showCandidates={showCandidates}
            fitKey={fitKey}
            sim={sim}
            twin={twin}
            signals={signals}
            preclears={activePreclears(events, cams.now, runtime?.speed ?? 1)}
            selectedLink={link}
            onPickLink={setLink}
          />
          <ul className="cam-legend fleet-legend" aria-label="Camera legend">
            <li>
              <span className="sw sw-stream" aria-hidden /> stream camera
            </li>
            <li>
              <span className="sw sw-snapshot" aria-hidden /> snapshot camera (every few min)
            </li>
            <li>
              <span className="sw sw-unmapped" aria-hidden /> not mapped to a light
            </li>
            <li>
              <span className="sw sw-cluster" aria-hidden /> group: worst health shown
            </li>
            {showCandidates && (
              <>
                <li>
                  <span className="sw sw-contiguous" aria-hidden /> candidate: corridor extension
                </li>
                <li>
                  <span className="sw sw-separate" aria-hidden /> candidate: separate cluster
                </li>
              </>
            )}
          </ul>
          <p className="sub map-note">
            {showCandidates &&
              "Pilot candidates are a proposal from edge/reports/pilot_candidates (not live data). "}
            {twin?.attribution}
          </p>
        </Card>
        <div className="stack">
          <Card
            title="Saved so far (shadow baseline)"
            sub="The running strategy against today's plans, measured live. Both are simulations."
          >
            <ShadowPanel sim={sim} />
          </Card>
          <Card title="Emergency corridor">
            <EmergencyPanel emergencies={emergencies} signals={signals} />
          </Card>
          <Card title="Intersections" sub="Detector queues of the simulation. Click to inspect.">
            <div className="scroll">
              <StatusList views={views} selected={selected} onSelect={setPicked} />
            </div>
          </Card>
        </div>
      </div>

      <h2>Signals and events</h2>
      <div className="grid g-2">
        <Card
          title="Signal control"
          sub="Last command the safety gateway accepted, and what the controller reports."
        >
          <SignalPanel signals={Object.values(signals)} />
        </Card>
        <Card title="Event log" sub="All modules, newest first. Rejected commands appear here.">
          <EventLog events={events} />
        </Card>
      </div>

      <Card
        title="Operator briefing"
        sub="Written from the log events of all modules. Information only: it never changes a signal."
      >
        <BriefingPanel briefing={briefing} />
      </Card>

      <h2>IZUM cameras (observability only)</h2>
      <Card
        title="Camera fleet"
        sub="Every IZUM camera the edge samples: a few as streams, most as snapshots every few minutes. Select one to open its card. Numbers only, never used for signal control."
      >
        <CameraFleet
          cameras={cams.cameras}
          status={cams.status}
          now={cams.now}
          selected={selCamera?.view.camera_id ?? null}
          onSelect={pickCamera}
        />
      </Card>
      <div className="grid g-2 g-top">
        <Card
          title="Camera"
          sub="Numbers only, never used for signal control. The label says whether they are live, recorded or synthetic."
        >
          <LiveCameras
            cameras={cams.cameras}
            status={cams.status}
            now={cams.now}
            selected={selCamera?.view.camera_id ?? null}
            onSelect={pickCamera}
            history={cams.history}
            loadHistory={cams.loadHistory}
          />
        </Card>
        <Card
          title={selected ? `Camera vs simulation: ${prettyId(selected)}` : "Camera vs simulation"}
          sub="Camera lanes next to the simulated approach queues, paired by lane map id. Two sources, never merged."
        >
          <LiveVsSimPanel
            intersectionId={selected}
            camera={selectedLightCamera}
            sim={selView}
            now={cams.now}
          />
        </Card>
      </div>

      <footer className="foot">Backend: {API_URL}</footer>
    </>
  );
}
