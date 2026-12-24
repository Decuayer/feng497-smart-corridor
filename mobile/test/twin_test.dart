import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/config.dart';
import 'package:smart_corridor/models.dart';
import 'package:smart_corridor/twin.dart';

import 'fakes.dart';

LogEvent ev(
  String id,
  String type,
  DateTime ts, {
  String? iid,
  String corr = 'c1',
  Map<String, Object> data = const {},
}) => LogEvent.fromJson(logEvent(id, type, ts, iid: iid, correlation: corr, data: data));

void main() {
  final now = DateTime.utc(2026, 12, 24, 12);
  DateTime ago(int s) => now.subtract(Duration(seconds: s));

  test('green wave: ends with preemption_ended, counts down with the simulation speed', () {
    final events = [
      ev('1', 'preemption_started', ago(10), iid: 'basmane', data: {'eta_s': 60}),
      ev('2', 'preemption_started', ago(20), iid: 'lozan', data: {'eta_s': 15}),
      ev('3', 'preemption_started', ago(30), iid: 'montro', data: {'eta_s': 5}),
      ev('4', 'preemption_ended', ago(2), iid: 'montro'),
    ];
    final at1 = activePreclears(events, now);
    expect([for (final p in at1) (p.intersectionId, p.etaS)], [('lozan', null), ('basmane', 50)]);
    expect(activePreclears(events, now, speed: 4).last.etaS, 20);
  });

  test('a green wave whose end was lost disappears', () {
    expect(activePreclears([ev('1', 'preemption_started', ago(400), iid: 'x')], now), isEmpty);
  });

  test('operator commands are never merged, repeats of one detector are', () {
    final groups = groupEvents([
      ev('a', 'operator_command', ago(1)),
      ev('b', 'operator_command', ago(2)),
      ev('c', 'sensor_offline', ago(3), data: {'detector_id': 'd1'}),
      ev('d', 'sensor_offline', ago(9), data: {'detector_id': 'd1'}),
      ev('e', 'sensor_offline', ago(9), data: {'detector_id': 'd2'}),
    ]);
    expect([for (final g in groups) g.count], [1, 1, 2, 1]);
    expect(groups[2].first, ago(9));
  });

  test('only synthetic camera events are hidden in presentation mode', () {
    final syn = {'synthetic': true, 'detector_id': 'izum-camera:x'};
    expect(isSyntheticCameraEvent(ev('1', 'sensor_offline', now, data: syn)), isTrue);
    expect(
      isSyntheticCameraEvent(ev('2', 'sensor_offline', now, data: {...syn, 'synthetic': false})),
      isFalse,
    );
    expect(
      isSyntheticCameraEvent(
        ev('3', 'sensor_offline', now, data: {'detector_id': 'sumo-camera-lozan'}),
      ),
      isFalse,
    );
  });

  test('provenance: simulation, stale simulation, synthetic', () {
    final sim = SimMetrics.parse(simJson, at: now)!;
    Provenance p(SimMetrics? s, AiRuntime? r, DateTime at) =>
        provenanceOf(runtime: r, sim: s, hasData: true, now: at);
    expect(p(sim, null, now), Provenance.simulation);
    expect(p(sim, null, now.add(const Duration(minutes: 1))), Provenance.simulationStale);
    expect(p(null, null, now), Provenance.synthetic);
    expect(p(null, AiRuntime.parse(runtimeJson()), now), Provenance.simulation);
    expect(sim.lights.keys, ['lozan']); // a light without a measured delay has none, not zero
  });

  test('camera counts: null stays null, not zero', () {
    final c = CameraInfo.fromJson({
      'camera_id': 'x',
      'display_name': 'X',
      'state': 'ONLINE',
      'provenance': {'label': 'SYNTHETIC'},
      'observation': null,
    });
    expect(c.vehicles, isNull);
    expect(c.live, isFalse);
  });

  test('a release build refuses plain http', () {
    expect(serverUrlProblem('http://10.0.2.2:8000', release: true), isNotNull);
    expect(serverUrlProblem('https://corridor.example.com', release: true), isNull);
    expect(serverUrlProblem('http://10.0.2.2:8000', release: false), isNull);
    expect(serverUrlProblem('corridor', release: false), isNotNull);
  });
}
