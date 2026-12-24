import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/api_client.dart';
import 'package:smart_corridor/app_state.dart';
import 'package:smart_corridor/models.dart';

// JSON copied from the real backend (develop, DEMO_MODE) so the app is tested against its shapes.
const intersectionJson = {
  'intersection_id': 'lozan',
  'status': 'online',
  'approaches': {
    'N': {
      'ts': '2026-12-21T12:14:34.393000Z',
      'intersection_id': 'lozan',
      'approach': 'N',
      'queue_length_m': 24.6,
      'occupancy_pct': 30.8,
      'vehicle_counts': {
        'car': 6,
        'light_commercial': 0,
        'bus': 0,
        'ambulance': 0,
        'fire_truck': 0,
      },
      'inference_ms': 88.7,
    },
    'NE': {
      'ts': '2026-12-21T12:14:34.393000Z',
      'intersection_id': 'lozan',
      'approach': 'NE',
      'queue_length_m': 22.1,
      'occupancy_pct': 27.1,
      'vehicle_counts': {'car': 10},
    },
  },
  'total_queue_m': 46.7,
};

const emergencyJson = {
  'ts': '2026-12-21T12:15:00.513000Z',
  'request_id': '79c17493-4373-4add-a0b1-27dec1e7e916',
  'vehicle_id': 'demo-ambulance-01',
  'kind': 'ambulance',
  'lat': 38.42416,
  'lon': 27.13764,
  'next_intersections': ['cankaya', 'konak_pier'],
  'active': true,
};

AppState newState() => AppState(
  api: ApiClient(baseUrl: 'http://localhost:8000'),
  idToken: ({bool force = false}) async => 'token',
);

String msg(String type, Object data) => jsonEncode({'type': type, 'data': data});

void main() {
  test('parses an intersection view like the backend sends it', () {
    final v = IntersectionView.fromJson(intersectionJson);
    expect(v.id, 'lozan');
    expect(v.sortedApproaches, ['N', 'NE']);
    expect(v.approaches['N']!.vehicles, 6);
    expect(v.totalQueueM, closeTo(46.7, 0.001));
  });

  test('approach labels sort in compass order, second arms after the first', () {
    final l = ['W', 'E2', 'N', 'SE', 'E', 'NW'];
    l.sort(compareApproach);
    expect(l, ['N', 'E', 'E2', 'SE', 'W', 'NW']);
  });

  test('snapshot, telemetry and emergency messages update the state', () {
    final s = newState();
    s.handleMessage(
      msg('snapshot', {
        'intersections': [intersectionJson],
        'signals': [],
        'cameras': [],
        'ai_runtime': null,
        'sim_metrics': null,
      }),
    );
    expect(s.views.keys, ['lozan']);

    s.handleMessage(
      msg('telemetry', {
        'ts': '2026-12-21T12:15:01.514000Z',
        'intersection_id': 'lozan',
        'approach': 'N',
        'queue_length_m': 40.0,
        'occupancy_pct': 50.0,
        'vehicle_counts': {'car': 12},
        'inference_ms': 90.0,
      }),
    );
    expect(s.views['lozan']!.approaches['N']!.queueLengthM, 40.0);
    expect(s.history['lozan|N']!.length, 1);

    s.handleMessage(
      msg('telemetry', {
        'ts': '2026-12-21T12:15:02.514000Z',
        'intersection_id': 'basmane', // an intersection that was not in the snapshot
        'approach': 'S',
        'queue_length_m': 10.0,
        'occupancy_pct': 5.0,
        'vehicle_counts': {},
      }),
    );
    expect(s.views['basmane']!.status, 'online');

    s.handleMessage(msg('emergency', emergencyJson));
    expect(s.emergencies.single.next, ['cankaya', 'konak_pier']);
    s.handleMessage(msg('emergency', {...emergencyJson, 'active': false}));
    expect(s.emergencies, isEmpty);
  });

  test('log events are kept newest first and capped', () {
    final s = newState();
    for (var i = 0; i < 220; i++) {
      s.handleMessage(
        msg('log', {
          'event_id': 'e$i',
          'ts': '2026-12-21T12:15:00+00:00',
          'component': 'backend',
          'severity': 'warning',
          'event_type': 'sensor_offline',
          'message': 'm$i',
        }),
      );
    }
    expect(s.logs.length, 200);
    expect(s.logs.first.id, 'e219');
  });

  test('bad or unknown messages are ignored', () {
    final s = newState();
    s.handleMessage('not json');
    s.handleMessage(jsonEncode([1, 2]));
    s.handleMessage(msg('camera', {'camera_id': 'x'}));
    expect(s.views, isEmpty);
  });

  test('BPR travel time matches backend/routing/bpr.py (v/c = 1 gives 1.15 * t0)', () {
    const l = Link(id: 'x', t0S: 100, capacityVph: 1000, volumeVph: 1000);
    expect(l.travelTimeS, closeTo(115, 1e-9));
  });

  test('briefing and route result parse', () {
    final b = Briefing.fromJson({
      'briefing_id': 'b1',
      'ts': '2026-12-21T12:00:00+00:00',
      'summary': 'Calm hour.',
      'provider': 'template',
      'fallback': true,
      'alerts': [
        {
          'severity': 'warning',
          'time_range': '12:00-ongoing',
          'text': 'Queue at Lozan',
          'intersection_id': 'lozan',
        },
      ],
    });
    expect(b.alerts.single.intersectionId, 'lozan');
    final r = RouteResult.fromJson({
      'ranked': [
        {'route_id': 'main', 'travel_time_s': 281.1, 'max_vc_ratio': 0.83},
      ],
      'balanced_split_vph': {'main': 700.0, 'alt': 500.0},
    });
    expect(r.ranked.single.routeId, 'main');
    expect(r.balancedSplitVph['alt'], 500.0);
  });

  test('websocket address uses ws/wss and keeps the port', () {
    final c = ApiClient(baseUrl: 'http://10.0.2.2:8000');
    expect(c.wsUri('t1').toString(), 'ws://10.0.2.2:8000/api/v1/ws?ticket=t1');
    c.baseUrl = 'https://corridor.example.com';
    expect(c.wsUri('t1').toString(), 'wss://corridor.example.com/api/v1/ws?ticket=t1');
  });
}
