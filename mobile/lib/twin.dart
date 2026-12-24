/// What the AI and its simulation report (`ai_runtime`, `sim_metrics`), and the lists derived from
/// them: the green wave and the grouped events. Mirrors dashboard/src/lib/{aiControl,greenwave}.ts.
library;

import 'models.dart';

/// Strategies the app can switch to (`set_controller`), best known names.
const Map<String, String> controllerNames = {
  'fixed_time': 'Today’s fixed plans',
  'optimised_fixed': 'Re-timed fixed plans',
  'actuated': 'Actuated',
  'webster': 'Webster',
  'max_pressure': 'Max-pressure',
  'dqn': 'Learned: DQN',
  'ippo': 'Learned: IPPO',
  'marl_v2': 'Learned: MARL v2',
};

/// `signal_command.issuer` in words.
const Map<String, String> issuerNames = {
  ...controllerNames,
  'marl_ppo': 'Learned: IPPO',
  'marl_dqn': 'Learned: DQN',
  'emergency_preemption': 'Emergency green wave',
  'manual_operator': 'Operator',
};

const Map<String, String> scenarioNames = {
  'pm_peak_100': 'Evening overload',
  'am_peak_100': 'Morning peak',
  'pm_peak_110': 'Evening overload +10 %',
  'pm_peak_120': 'Evening overload +20 %',
  'pm_incident': 'Evening overload with an incident',
  'pm_emergency': 'Evening overload with emergency vehicles',
  'event_kordon': 'Event on the Kordon',
  'offpeak': 'Off-peak',
  'live_camera': 'Demand from the Tekel camera',
};

String scenarioName(String id) =>
    scenarioNames[id] ??
    (id.startsWith('camera_calibrated_') ? 'Recorded camera session' : prettyId(id));

/// Routes of `dispatch_emergency.route_id`.
const Map<String, String> ambulanceRoutes = {
  'corridor': 'Corridor of the study (3 km)',
  'konak_to_alsancak': 'Konak → Alsancak',
  'alsancak_to_konak': 'Alsancak → Konak',
};

class LastCommand {
  const LastCommand({required this.id, required this.result, required this.reason});
  final String id;
  final String result; // applied | pending | rejected ...
  final String reason;
}

class AiRuntime {
  const AiRuntime({
    required this.controller,
    required this.scenario,
    required this.speed,
    required this.demandPct,
    required this.online,
    this.pending,
    this.notice,
    this.last,
  });

  final String controller;
  final String? pending;
  final String scenario;
  final double speed;
  final int demandPct;
  final bool online;
  final String? notice;
  final LastCommand? last;

  static AiRuntime? parse(Object? raw) {
    if (raw is! Map || raw['controller'] is! String) return null;
    final c = raw['last_command'];
    return AiRuntime(
      controller: raw['controller'] as String,
      pending: raw['controller_pending'] as String?,
      scenario: '${raw['scenario'] ?? ''}',
      speed: (raw['speed'] as num?)?.toDouble() ?? 1,
      demandPct: (raw['demand_pct'] as num?)?.toInt() ?? 100,
      online: raw['status'] != 'offline',
      notice: raw['notice'] as String?,
      last: c is Map
          ? LastCommand(
              id: '${c['command_id'] ?? ''}',
              result: '${c['result'] ?? ''}',
              reason: '${c['reason'] ?? ''}',
            )
          : null,
    );
  }
}

class LightDelay {
  const LightDelay(this.delayS, this.los, this.spillback);
  final double delayS;
  final String los;
  final bool spillback;
}

/// `sim_metrics`: what the running digital twin measures. Never field data.
class SimMetrics {
  const SimMetrics({
    required this.vehicles,
    required this.criticalVehicles,
    required this.waitingOutside,
    required this.speedKmh,
    required this.delayVehH,
    required this.spillbackLights,
    required this.lights,
    required this.at,
  });

  final int vehicles;
  final double? criticalVehicles;
  final int waitingOutside;
  final double speedKmh;
  final double delayVehH;
  final int spillbackLights;
  final Map<String, LightDelay> lights;
  final DateTime at; // when this phone (or, after a reload, the backend) got it

  static const staleAfter = Duration(seconds: 10);
  bool isLive(DateTime now) => now.difference(at) < staleAfter;

  static SimMetrics? parse(Object? raw, {required DateTime at}) {
    if (raw is! Map || raw['network'] is! Map) return null;
    final n = raw['network'] as Map;
    double d(String k) => (n[k] as num?)?.toDouble() ?? 0;
    return SimMetrics(
      vehicles: d('vehicles').round(),
      criticalVehicles: (n['critical_vehicles'] as num?)?.toDouble(),
      waitingOutside: d('waiting_outside').round(),
      speedKmh: d('mean_speed_kmh'),
      delayVehH: d('total_delay_veh_h'),
      spillbackLights: d('spillback_lights').round(),
      lights: {
        for (final l in ((raw['lights'] as List?) ?? const []).whereType<Map>())
          if (l['delay_s'] is num)
            '${l['id']}': LightDelay(
              (l['delay_s'] as num).toDouble(),
              '${l['los'] ?? '-'}',
              l['spillback'] == true,
            ),
      },
      at: at,
    );
  }
}

/// One camera of `GET /cameras`, for observation only (ADR 0006).
class CameraInfo {
  const CameraInfo({
    required this.id,
    required this.name,
    required this.label,
    required this.state,
    required this.vehicles,
    required this.lastSeen,
    this.offlineAtSource = false,
  });

  final String id;
  final String name;

  /// The municipality served no picture when the camera was last checked.
  final bool offlineAtSource;
  final String label; // the backend's provenance label, e.g. SYNTHETIC
  final String state;
  final int? vehicles; // null = nothing analysed, not zero
  final DateTime? lastSeen;

  bool get online => state == 'ONLINE' || state == 'DEGRADED';
  bool get live => label.startsWith('LIVE');

  factory CameraInfo.fromJson(Map<String, dynamic> j) {
    final counts = (j['observation'] as Map?)?['counts_by_class'] as Map?;
    final stale = j['stale'] == true;
    return CameraInfo(
      id: '${j['camera_id']}',
      name: '${j['display_name'] ?? j['camera_id']}',
      label: '${(j['provenance'] as Map?)?['label'] ?? ''}',
      state: stale ? 'STALE' : '${j['state'] ?? 'OFFLINE'}',
      vehicles: counts?.values.whereType<num>().fold<int>(0, (a, b) => a + b.toInt()),
      lastSeen: DateTime.tryParse('${j['last_seen'] ?? ''}'),
      offlineAtSource: (j['review'] as Map?)?['verdict'] == 'offline_at_source',
    );
  }
}

/// A light that is being pre-cleared for an emergency vehicle right now.
class Preclear {
  const Preclear(this.intersectionId, this.etaS);
  final String intersectionId;

  /// Seconds until the vehicle arrives; null = arriving or unknown.
  final int? etaS;
}

/// From the AI's log: every `preemption_started` without its `preemption_ended`. The ETA is in
/// simulated seconds and counts down with the simulation speed.
List<Preclear> activePreclears(List<LogEvent> events, DateTime now, {double speed = 1}) {
  final open = <String, LogEvent>{};
  final sorted = [...events]..sort((a, b) => a.ts.compareTo(b.ts));
  for (final e in sorted) {
    if (e.intersectionId == null) continue;
    final key = '${e.intersectionId}|${e.correlationId}';
    if (e.eventType == 'preemption_started') open[key] = e;
    if (e.eventType == 'preemption_ended') open.remove(key);
  }
  final out = [
    for (final e in open.values)
      // ASSUMPTION: a wave older than 5 min whose end never arrived is over (lost message).
      if (now.difference(e.ts) < const Duration(minutes: 5))
        Preclear(e.intersectionId!, _left(e, now, speed)),
  ];
  return out..sort((a, b) => (a.etaS ?? -1).compareTo(b.etaS ?? -1));
}

int? _left(LogEvent e, DateTime now, double speed) {
  final eta = e.data['eta_s'];
  if (eta is! num) return null;
  final left = eta - now.difference(e.ts).inMilliseconds / 1000 * speed;
  return left > 0 ? left.round() : null;
}

enum EventKind { traffic, emergency, sensors, commands, system }

EventKind kindOf(LogEvent e) {
  final t = e.eventType;
  if (t.startsWith('sensor_') || t.startsWith('link_') || t.startsWith('camera')) {
    return EventKind.sensors;
  }
  if (t.startsWith('preemption') || t.startsWith('emergency') || t.startsWith('recovery')) {
    return EventKind.emergency;
  }
  if (t == 'operator_command' || t.startsWith('signal_command')) return EventKind.commands;
  if (t.contains('congestion') ||
      t.contains('spillback') ||
      t.contains('incident') ||
      t.contains('accident') ||
      t.contains('lane_closure') ||
      t.contains('forecast')) {
    return EventKind.traffic;
  }
  return EventKind.system;
}

/// An outage (or its end) of synthetic cameras only: test data, not a problem of the system.
bool isSyntheticCameraEvent(LogEvent e) =>
    e.eventType.startsWith('sensor_') &&
    e.data['synthetic'] == true &&
    '${e.data['detector_id']}'.startsWith('izum-camera');

/// Equal events in one row.
class EventGroup {
  EventGroup(this.newest) : first = newest.ts;
  final LogEvent newest;
  DateTime first;
  int count = 1;
}

/// Groups repeats (same type, place, source and severity), newest first. Events that name the same
/// outage again and again would otherwise push everything else off the screen.
List<EventGroup> groupEvents(Iterable<LogEvent> newestFirst) {
  final groups = <String, EventGroup>{};
  for (final e in newestFirst) {
    final what = e.eventType == 'operator_command' ? e.id : '${e.data['detector_id'] ?? ''}';
    final key = '${e.eventType}|${e.severity}|${e.intersectionId}|${e.component}|$what';
    final g = groups[key];
    if (g == null) {
      groups[key] = EventGroup(e);
    } else {
      g.count += 1;
      if (e.ts.isBefore(g.first)) g.first = e.ts;
    }
  }
  return groups.values.toList();
}

/// Where the numbers on the screen come from.
enum Provenance { waiting, simulation, simulationStale, synthetic }

Provenance provenanceOf({
  required AiRuntime? runtime,
  required SimMetrics? sim,
  required bool hasData,
  required DateTime now,
}) {
  if (sim != null) {
    return sim.isLive(now) ? Provenance.simulation : Provenance.simulationStale;
  }
  if (runtime != null) return runtime.online ? Provenance.simulation : Provenance.simulationStale;
  // Queues without any simulation behind them: the backend's or the bench's generator.
  return hasData ? Provenance.synthetic : Provenance.waiting;
}
