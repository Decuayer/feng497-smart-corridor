/// Plain data classes for the backend's /api/v1 JSON (backend/app/main.py).
///
/// `inference_ms` of the queue messages is left out on purpose: in the demo it is a made-up field of
/// the simulation's virtual detectors, not a measurement (ADR 0011).
library;

double _d(Object? v) => (v is num) ? v.toDouble() : 0.0;
String _s(Object? v) => v?.toString() ?? '';

/// Compass order used for approach labels (N, NE, ..., E2 for a second arm).
const List<String> compassOrder = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];

int compareApproach(String a, String b) {
  int rank(String x) {
    final base = x.replaceAll(RegExp(r'\d+$'), '');
    final i = compassOrder.indexOf(base);
    return (i < 0 ? compassOrder.length : i) * 10 +
        (int.tryParse(RegExp(r'\d+$').stringMatch(x) ?? '') ?? 0);
  }

  return rank(a).compareTo(rank(b));
}

String prettyId(String id) => id
    .split('_')
    .where((w) => w.isNotEmpty)
    .map((w) => w[0].toUpperCase() + w.substring(1))
    .join(' ');

class Session {
  const Session({required this.token, required this.username, required this.role});
  final String token;
  final String username;
  final String role; // viewer | operator | admin

  bool get isOperator => role == 'operator' || role == 'admin';

  factory Session.fromJson(Map<String, dynamic> j) =>
      Session(token: _s(j['access_token']), username: _s(j['username']), role: _s(j['role']));
}

class ApproachReading {
  ApproachReading({
    required this.approach,
    required this.queueLengthM,
    required this.occupancyPct,
    required this.counts,
    required this.ts,
  });

  final String approach;
  final double queueLengthM;
  final double occupancyPct;
  final Map<String, int> counts;
  final DateTime ts;

  int get vehicles => counts.values.fold(0, (a, b) => a + b);

  factory ApproachReading.fromJson(Map<String, dynamic> j) {
    final raw = (j['vehicle_counts'] as Map?) ?? const {};
    return ApproachReading(
      approach: _s(j['approach']),
      queueLengthM: _d(j['queue_length_m']),
      occupancyPct: _d(j['occupancy_pct']),
      counts: raw.map((k, v) => MapEntry(_s(k), (v as num?)?.toInt() ?? 0)),
      ts: DateTime.tryParse(_s(j['ts'])) ?? DateTime.now().toUtc(),
    );
  }
}

class IntersectionView {
  IntersectionView({required this.id, required this.status, required this.approaches});

  final String id;
  String status; // online | stale | offline
  final Map<String, ApproachReading> approaches;

  double get totalQueueM => approaches.values.fold(0.0, (a, r) => a + r.queueLengthM);

  List<String> get sortedApproaches => approaches.keys.toList()..sort(compareApproach);

  factory IntersectionView.fromJson(Map<String, dynamic> j) {
    final arms = (j['approaches'] as Map?) ?? const {};
    return IntersectionView(
      id: _s(j['intersection_id']),
      status: _s(j['status']),
      approaches: {
        for (final e in arms.entries)
          _s(e.key): ApproachReading.fromJson(Map<String, dynamic>.from(e.value as Map)),
      },
    );
  }
}

class Metrics {
  const Metrics({
    this.uptimeS = 0,
    this.intersections = 0,
    this.online = 0,
    this.stale = 0,
    this.offline = 0,
    this.avgTotalQueueM = 0,
    this.activeEmergencies = 0,
    this.messagesIngested = 0,
    this.messagesRejected = 0,
  });

  final int uptimeS;
  final int intersections;
  final int online;
  final int stale;
  final int offline;
  final double avgTotalQueueM;
  final int activeEmergencies;
  final int messagesIngested;
  final int messagesRejected;

  factory Metrics.fromJson(Map<String, dynamic> j) => Metrics(
    uptimeS: (j['uptime_s'] as num?)?.toInt() ?? 0,
    intersections: (j['intersections'] as num?)?.toInt() ?? 0,
    online: (j['online'] as num?)?.toInt() ?? 0,
    stale: (j['stale'] as num?)?.toInt() ?? 0,
    offline: (j['offline'] as num?)?.toInt() ?? 0,
    avgTotalQueueM: _d(j['avg_total_queue_m']),
    activeEmergencies: (j['active_emergencies'] as num?)?.toInt() ?? 0,
    messagesIngested: (j['messages_ingested'] as num?)?.toInt() ?? 0,
    messagesRejected: (j['messages_rejected'] as num?)?.toInt() ?? 0,
  );
}

class Emergency {
  const Emergency({
    required this.vehicleId,
    required this.kind,
    required this.next,
    required this.active,
    required this.ts,
    this.requestId = '',
    this.lat,
    this.lon,
  });

  final String vehicleId;
  final String kind; // ambulance | fire
  final List<String> next; // intersection ids, nearest first
  final bool active;
  final DateTime ts;
  final String requestId;
  final double? lat;
  final double? lon;

  factory Emergency.fromJson(Map<String, dynamic> j) => Emergency(
    vehicleId: _s(j['vehicle_id']),
    kind: _s(j['kind']),
    next: ((j['next_intersections'] as List?) ?? const []).map(_s).toList(),
    active: j['active'] != false,
    requestId: _s(j['request_id']),
    ts: DateTime.tryParse(_s(j['ts'])) ?? DateTime.now().toUtc(),
    lat: (j['lat'] as num?)?.toDouble(),
    lon: (j['lon'] as num?)?.toDouble(),
  );
}

/// One light of GET /registry (24 lights; `cls` is "pilot" for the six KPI intersections).
class RegistryLight {
  const RegistryLight({
    required this.id,
    required this.name,
    required this.cls,
    required this.lat,
    required this.lon,
  });

  final String id;
  final String name;
  final String cls;
  final double lat;
  final double lon;

  bool get isPilot => cls == 'pilot';

  factory RegistryLight.fromJson(Map<String, dynamic> j) {
    final loc = (j['location'] as Map?) ?? const {};
    return RegistryLight(
      id: _s(j['id']),
      name: _s(j['display_name']).isEmpty ? prettyId(_s(j['id'])) : _s(j['display_name']),
      cls: _s(j['class']),
      lat: _d(loc['lat']),
      lon: _d(loc['lon']),
    );
  }
}

/// One strategy in an area: mean, 95 % CI and the paired change against today's plans.
class AreaResult {
  const AreaResult({
    required this.strategy,
    required this.delayVehH,
    required this.ci,
    required this.sideStreetS,
    this.changePct,
    this.changeCi,
  });

  final String strategy;
  final double delayVehH;
  final double ci;
  final double? sideStreetS; // null: no side street vehicle was measured
  final double? changePct; // null for today's plans
  final double? changeCi;

  /// The interval of the change does not include zero.
  bool get clear => changePct != null && changePct!.abs() > (changeCi ?? 0);
}

/// `areas` of GET /registry: a pilot area with a simulation network of its own.
class PilotArea {
  const PilotArea({
    required this.id,
    required this.name,
    required this.counted,
    required this.lights,
    required this.results,
    required this.seeds,
  });

  final String id;
  final String name;
  final bool counted; // one street is counted; otherwise all traffic is assumed
  final List<RegistryLight> lights;
  final Map<String, List<AreaResult>> results; // by scenario
  final int seeds;

  factory PilotArea.fromJson(Map<String, dynamic> j) {
    final scenarios = ((j['results'] as Map?)?['scenarios'] as Map?) ?? const {};
    Map m(Object? v) => (v as Map?) ?? const {};
    return PilotArea(
      id: _s(j['id']),
      name: _s(j['name']),
      counted: j['demand'] == 'counted',
      lights: ((j['intersections'] as List?) ?? const [])
          .map((e) => RegistryLight.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      seeds: scenarios.values.isEmpty ? 0 : (m(scenarios.values.first)['seeds'] as List).length,
      results: {
        for (final sc in scenarios.entries)
          '${sc.key}': [
            for (final st in m(m(sc.value)['strategies']).entries)
              AreaResult(
                strategy: '${st.key}',
                delayVehH: _d(m(m(st.value)['total_delay_veh_h'])['mean']),
                ci: _d(m(m(st.value)['total_delay_veh_h'])['ci95']),
                sideStreetS: (m(m(st.value)['side_street_delay_p95_s'])['mean'] as num?)
                    ?.toDouble(),
                changePct: (m(m(st.value)['total_delay_veh_h'])['change_pct'] as num?)?.toDouble(),
                changeCi: (m(m(st.value)['total_delay_veh_h'])['change_ci95_pct'] as num?)
                    ?.toDouble(),
              ),
          ],
      },
    );
  }
}

class BriefingAlert {
  const BriefingAlert({
    required this.severity,
    required this.timeRange,
    required this.text,
    this.intersectionId,
  });

  final String severity; // info | warning | critical
  final String timeRange;
  final String text;
  final String? intersectionId;

  factory BriefingAlert.fromJson(Map<String, dynamic> j) => BriefingAlert(
    severity: _s(j['severity']),
    timeRange: _s(j['time_range']),
    text: _s(j['text']),
    intersectionId: j['intersection_id'] as String?,
  );
}

class Briefing {
  const Briefing({
    required this.id,
    required this.ts,
    required this.summary,
    required this.provider,
    required this.fallback,
    required this.alerts,
  });

  final String id;
  final DateTime ts;
  final String summary;
  final String provider; // template | ollama | openai_compatible
  final bool fallback;
  final List<BriefingAlert> alerts;

  factory Briefing.fromJson(Map<String, dynamic> j) => Briefing(
    id: _s(j['briefing_id']),
    ts: DateTime.tryParse(_s(j['ts'])) ?? DateTime.now().toUtc(),
    summary: _s(j['summary']),
    provider: _s(j['provider']),
    fallback: j['fallback'] == true,
    alerts: ((j['alerts'] as List?) ?? const [])
        .map((a) => BriefingAlert.fromJson(Map<String, dynamic>.from(a as Map)))
        .toList(),
  );
}

class LogEvent {
  const LogEvent({
    required this.id,
    required this.ts,
    required this.component,
    required this.severity,
    required this.eventType,
    required this.message,
    this.intersectionId,
    this.correlationId = '',
    this.data = const {},
  });

  final String id;
  final DateTime ts;
  final String component;
  final String severity; // debug | info | warning | error | critical
  final String eventType;
  final String message;
  final String? intersectionId;
  final String correlationId;
  final Map<String, dynamic> data;

  bool get isProblem => const {'warning', 'error', 'critical'}.contains(severity);

  factory LogEvent.fromJson(Map<String, dynamic> j) => LogEvent(
    id: _s(j['event_id']),
    ts: DateTime.tryParse(_s(j['ts'])) ?? DateTime.now().toUtc(),
    component: _s(j['component']),
    severity: _s(j['severity']),
    eventType: _s(j['event_type']),
    message: _s(j['message']),
    intersectionId: j['intersection_id'] as String?,
    correlationId: _s(j['correlation_id']),
    data: (j['data'] as Map?)?.cast<String, dynamic>() ?? const {},
  );
}

class Link {
  const Link({
    required this.id,
    required this.t0S,
    required this.capacityVph,
    required this.volumeVph,
  });

  final String id;
  final double t0S;
  final double capacityVph;
  final double volumeVph;

  double get fullPct => 100 * volumeVph / capacityVph;

  /// BPR travel time, t = t0 * (1 + 0.15 * (v/c)^4); same constants as backend/routing/bpr.py.
  double get travelTimeS => t0S * (1 + 0.15 * _pow4(volumeVph / capacityVph));

  factory Link.fromJson(Map<String, dynamic> j) => Link(
    id: _s(j['id']),
    t0S: _d(j['t0_s']),
    capacityVph: _d(j['capacity_vph']),
    volumeVph: _d(j['volume_vph']),
  );
}

double _pow4(double x) => x * x * x * x;

class RankedRoute {
  const RankedRoute({required this.routeId, required this.travelTimeS, required this.maxVcRatio});

  final String routeId;
  final double travelTimeS;
  final double maxVcRatio;

  factory RankedRoute.fromJson(Map<String, dynamic> j) => RankedRoute(
    routeId: _s(j['route_id']),
    travelTimeS: _d(j['travel_time_s']),
    maxVcRatio: _d(j['max_vc_ratio']),
  );
}

class RouteResult {
  const RouteResult({required this.ranked, required this.balancedSplitVph});

  final List<RankedRoute> ranked; // fastest first
  final Map<String, double> balancedSplitVph;

  factory RouteResult.fromJson(Map<String, dynamic> j) => RouteResult(
    ranked: ((j['ranked'] as List?) ?? const [])
        .map((r) => RankedRoute.fromJson(Map<String, dynamic>.from(r as Map)))
        .toList(),
    balancedSplitVph: {
      for (final e in ((j['balanced_split_vph'] as Map?) ?? const {}).entries)
        _s(e.key): _d(e.value),
    },
  );
}

class HistoryPoint {
  const HistoryPoint({required this.ts, required this.queueLengthM, required this.occupancyPct});

  final DateTime ts;
  final double queueLengthM;
  final double occupancyPct;

  factory HistoryPoint.fromJson(Map<String, dynamic> j) => HistoryPoint(
    ts: DateTime.tryParse(_s(j['ts'])) ?? DateTime.now().toUtc(),
    queueLengthM: _d(j['queue_length_m']),
    occupancyPct: _d(j['occupancy_pct']),
  );
}
