"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { ApproachCharts } from "@/components/ApproachCharts";
import { BriefingPanel } from "@/components/BriefingPanel";
import { BprCurve, RouteBalance } from "@/components/BprPanel";
import { Card, Empty } from "@/components/Card";
import { QueueRanking, VehicleMix } from "@/components/CompareCharts";
import { EmergencyPanel } from "@/components/EmergencyPanel";
import { EventLog } from "@/components/EventLog";
import { KpiTargets } from "@/components/KpiTargets";
import { KpiTiles } from "@/components/KpiTiles";
import { LatencyChart, ThroughputChart } from "@/components/PerformanceCharts";
import { QueueTimeline } from "@/components/QueueTimeline";
import { SignalPanel } from "@/components/SignalPanel";
import { StatusList } from "@/components/StatusList";
import { logout, useSession } from "@/lib/auth";
import { API_URL } from "@/lib/config";
import { prettyId } from "@/lib/locations";
import { useTrafficStream } from "@/lib/useTrafficStream";

// Leaflet touches `window`, so it must only load in the browser.
const MapView = dynamic(() => import("@/components/MapView"), {
  ssr: false,
  loading: () => <Empty>Loading map...</Empty>,
});

export function Dashboard() {
  const session = useSession();
  const { connected, views, emergencies, history, metrics, lights, signals, events, briefing } =
    useTrafficStream();
  const [picked, setPicked] = useState<string | null>(null);
  const selected = picked ?? views[0]?.intersection_id ?? null; // default: the first one

  const ids = views.map((v) => v.intersection_id);
  const selView = views.find((v) => v.intersection_id === selected);

  return (
    <main className="page">
      <header className="top">
        <div>
          <h1>Traffic Control Center</h1>
          <p className="sub">
            Izmir pilot: Alsancak - Çankaya - Konak. Live telemetry over MQTT and WebSocket.
          </p>
        </div>
        <div className="top-right">
          {session && (
            <div className="user">
              <span>{session.username}</span>
              <span className="badge">{session.role}</span>
              <button className="btn btn-ghost" onClick={logout}>
                Sign out
              </button>
            </div>
          )}
          <div className={connected ? "pill pill-ok" : "pill pill-bad"}>
            <span className="dot" /> {connected ? "Live" : "Disconnected"}
          </div>
        </div>
      </header>

      {!connected && (
        <div className="banner">
          No live connection to the backend at <code>{API_URL}</code>. Start it (demo mode needs no
          Docker, see README) and this page will reconnect by itself.
        </div>
      )}

      <KpiTiles views={views} history={history} metrics={metrics} emergencies={emergencies} />

      <h2>Network overview</h2>
      <div className="grid g-map">
        <Card
          title="Live map"
          sub="Marker size and colour = total queue. Red dashed line = active emergency corridor."
        >
          <MapView views={views} lights={lights} emergencies={emergencies} onSelect={setPicked} />
        </Card>
        <div className="stack">
          <Card title="Intersections" sub="Click one to inspect it">
            <StatusList views={views} selected={selected} onSelect={setPicked} />
          </Card>
          <Card title="Emergency corridor">
            <EmergencyPanel emergencies={emergencies} signals={signals} />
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

      <h2>Congestion analytics</h2>
      <Card
        title="Total queue over time"
        sub="Last 2 minutes, one line per intersection (sum of its approaches). The dashed line is the average of the pilots."
      >
        <QueueTimeline history={history} ids={ids} selected={selected} />
      </Card>

      <div className="grid g-2">
        <Card
          title={
            selView ? `Approach detail: ${prettyId(selView.intersection_id)}` : "Approach detail"
          }
          sub="Which arm is the bottleneck right now. Bars turn amber and red as they fill."
        >
          <ApproachCharts view={selView} />
        </Card>
        <Card title="Bottleneck ranking" sub="Current total queue, worst first.">
          <QueueRanking views={views} />
        </Card>
      </div>

      <div className="grid g-3">
        <Card
          title="Vehicle mix"
          sub="Cars, buses and emergency vehicles currently counted by the edge cameras."
        >
          <VehicleMix views={views} />
        </Card>
        <Card
          title="BPR delay curve"
          sub="How fast travel time grows as volume approaches road capacity."
        >
          <BprCurve />
        </Card>
        <Card title="Route balancing" sub="Calls the routing API (BPR) on the demo road network.">
          <RouteBalance />
        </Card>
      </div>

      <h2>System performance</h2>
      <div className="grid g-2">
        <Card
          title="Edge inference latency"
          sub="From the YOLOv8-nano devices. Proposal target: under 85 ms."
        >
          <LatencyChart history={history} />
        </Card>
        <Card title="Telemetry throughput" sub="Messages per second arriving at the backend.">
          <ThroughputChart history={history} />
        </Card>
      </div>

      <Card
        title="Project KPIs: baseline vs target"
        sub="From section 7 of the proposal. Edit public/kpi.json to add measured results from SUMO and MARL."
      >
        <KpiTargets />
      </Card>

      <footer className="foot">Backend: {API_URL}</footer>
    </main>
  );
}
