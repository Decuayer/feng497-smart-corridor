import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:smart_corridor/api_client.dart';
import 'package:smart_corridor/app_state.dart';
import 'package:smart_corridor/auth_service.dart';
import 'package:smart_corridor/main.dart';
import 'package:smart_corridor/models.dart';
import 'package:smart_corridor/settings.dart';

String msg(String type, Object? data) => jsonEncode({'type': type, 'data': data});

/// Copied from `GET /ai/runtime` of the demo stack on 2026-12-24.
Map<String, Object?> runtimeJson({String controller = 'max_pressure', Map<String, Object>? last}) =>
    {
      'controller': controller,
      'scenario': 'pm_peak_100',
      'fixture': 'izmir_twin_v2_pm_peak_100',
      'demand_source': 'izum_profile',
      'speed': 1.0,
      'sim_time_s': 1832.0,
      'guard': false,
      'gate': false,
      'demand_pct': 100,
      'shadow': false,
      'status': 'online',
      'last_command': ?last,
    };

/// Copied from `GET /ai/metrics` (`latest`), shortened.
const simJson = {
  'network': {
    'vehicles': 1330,
    'waiting_outside': 1593,
    'throughput_veh_h': 11340.0,
    'total_delay_veh_h': 1105.98,
    'co2_kg': 132.67,
    'mean_speed_kmh': 32.8,
    'production_veh_km_h': 42738.5,
    'critical_vehicles': 2150.0,
    'spillback_lights': 2,
    'elapsed_s': 40.0,
  },
  'lights': [
    {'id': 'lozan', 'delay_s': 28.4, 'los': 'C', 'queue_veh': 34, 'spillback': false},
    {'id': 'basmane', 'delay_s': null, 'los': null, 'queue_veh': 0, 'spillback': false},
  ],
  'sim_time_s': 1832.0,
};

Map<String, Object> reading(String iid, String approach, double queue, DateTime ts) => {
  'ts': ts.toIso8601String(),
  'intersection_id': iid,
  'approach': approach,
  'queue_length_m': queue,
  'occupancy_pct': 30.8,
  'vehicle_counts': {'car': 6, 'bus': 1},
  'inference_ms': 71.0, // simulated field of the virtual detectors: must never be shown
};

Map<String, Object> logEvent(
  String id,
  String type,
  DateTime ts, {
  String severity = 'info',
  String? iid,
  String correlation = 'c1',
  Map<String, Object> data = const {},
}) => {
  'event_id': id,
  'ts': ts.toUtc().toIso8601String(),
  'component': 'backend',
  'severity': severity,
  'event_type': type,
  'message': 'message $id',
  'correlation_id': correlation,
  'intersection_id': ?iid,
  'data': data,
};

/// Invented numbers in the shape of `GET /registry` (`areas`).
const areaJson = {
  'id': 'area_b',
  'name': 'Yeşilyurt – Köstence Köprüsü',
  'twin': 'izmir_pilot_b',
  'demand': 'assumed',
  'intersections': [
    {
      'id': 'yesilyurt',
      'display_name': 'Yeşilyurt Kavşağı',
      'location': {'lat': 38.402, 'lon': 27.116},
    },
    {
      'id': 'eski_izmir',
      'display_name': 'Eski İzmir Cd.',
      'location': {'lat': 38.402, 'lon': 27.129},
    },
  ],
  'results': {
    'scenarios': {
      'am_peak_100': {
        'seeds': [1, 2, 3],
        'strategies': {
          'b0': {
            'total_delay_veh_h': {'mean': 200.0, 'ci95': 10.0},
            'side_street_delay_p95_s': {'mean': 40.0},
          },
          's1_acyclic': {
            'total_delay_veh_h': {
              'mean': 150.0,
              'ci95': 9.0,
              'change_pct': -25.0,
              'change_ci95_pct': 5.0,
            },
            'side_street_delay_p95_s': {'mean': 35.0},
          },
          'b1': {
            'total_delay_veh_h': {
              'mean': 204.0,
              'ci95': 9.0,
              'change_pct': 2.0,
              'change_ci95_pct': 5.0,
            },
            'side_street_delay_p95_s': {'mean': 20.0},
          },
        },
      },
    },
  },
};

/// A backend that records the commands it gets.
class FakeBackend {
  final List<Map<String, dynamic>> commands = [];
  int loginStatus = 200;
  String role = 'operator';

  http.Client get client => MockClient((r) async {
    final path = r.url.path.replaceFirst('/api/v1', '');
    if (path == '/auth/login') {
      return loginStatus == 200
          ? _json({'access_token': 't', 'username': 'demo', 'role': role})
          : http.Response('{"detail":"invalid username or password"}', loginStatus);
    }
    if (path == '/ai/control') {
      commands.add(jsonDecode(r.body) as Map<String, dynamic>);
      return _json({'command_id': 'cmd-1', 'command': 'x', 'published': true});
    }
    if (path == '/registry') {
      return _json({
        'intersections': [
          for (final (id, name) in [('lozan', 'Lozan'), ('basmane', 'Basmane')])
            {
              'id': id,
              'display_name': name,
              'class': 'pilot',
              'location': {'lat': 38.42, 'lon': 27.14},
            },
        ],
        'areas': [areaJson],
      });
    }
    if (path == '/links') {
      return _json([
        {'id': 'alsancak_konak_main', 't0_s': 240, 'capacity_vph': 1800, 'volume_vph': 1500},
        {'id': 'cankaya_link', 't0_s': 300, 'capacity_vph': 1200, 'volume_vph': 600},
      ]);
    }
    if (path == '/metrics') return _json({'intersections': 6, 'online': 6});
    if (path == '/ai/runtime') return _json(runtimeJson());
    if (path == '/ai/metrics') return _json({'latest': null, 'trail': []});
    if (path.endsWith('/history')) {
      final t0 = DateTime.utc(2026, 12, 24, 14);
      return _json([
        for (var i = 0; i < 60; i++)
          {
            'ts': t0.add(Duration(seconds: 2 * i)).toIso8601String(),
            'queue_length_m': 40.0 + i,
            'occupancy_pct': 20.0,
          },
      ]);
    }
    return _json([]);
  });

  static http.Response _json(Object? v) => http.Response.bytes(utf8.encode(jsonEncode(v)), 200);
}

/// A state with a running simulation, signed in as [role], without a socket.
Future<AppState> runningState(FakeBackend backend, {bool sim = true}) async {
  final s = AppState(
    api: ApiClient(baseUrl: 'http://localhost:8000', client: backend.client),
  );
  s.api.session = Session(token: 't', username: 'demo', role: backend.role);
  await s.loadAll();
  if (!sim) s.runtime = null;
  final now = DateTime.now().toUtc();
  for (final (iid, q) in [('lozan', 42.0), ('basmane', 210.0)]) {
    for (final a in ['N', 'NE', 'SW']) {
      s.handleMessage(msg('telemetry', reading(iid, a, q, now)));
    }
  }
  if (sim) s.handleMessage(msg('sim_metrics', simJson));
  s.connected = true;
  s.phase = Phase.ready;
  return s;
}

Settings englishSettings() => Settings()..turkish = false;

Future<void> pumpApp(
  WidgetTester tester,
  AppState state, {
  Settings? settings,
  Size size = const Size(360, 640),
  double textScale = 1,
}) async {
  tester.view.physicalSize = size * 2;
  tester.view.devicePixelRatio = 2;
  tester.platformDispatcher.textScaleFactorTestValue = textScale;
  addTearDown(tester.view.reset);
  addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
  // Batching timers of the state must not outlive the test.
  addTearDown(state.dispose);
  await tester.pumpWidget(
    CorridorApp(state: state, auth: AuthService(), settings: settings ?? englishSettings()),
  );
  await tester.pump(const Duration(seconds: 2));
}

Future<void> openTab(WidgetTester tester, String label) async {
  await tester.tap(
    find.descendant(of: find.byType(NavigationBar), matching: find.text(label)).last,
  );
  await tester.pump(const Duration(milliseconds: 500));
}
