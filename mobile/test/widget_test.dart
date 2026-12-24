import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/api_client.dart';
import 'package:smart_corridor/app_state.dart';
import 'package:smart_corridor/models.dart';
import 'package:smart_corridor/screens/intersection_screen.dart';
import 'package:smart_corridor/screens/live_screen.dart';

import 'fakes.dart';

Finder inList(String text) => find.textContaining(text, skipOffstage: true);

void main() {
  for (final scale in [1.0, 1.3, 2.0]) {
    for (final size in [const Size(320, 568), const Size(412, 915)]) {
      testWidgets('no overflow on any tab: ${size.width.round()} px, text ×$scale', (tester) async {
        final backend = FakeBackend();
        final s = await runningState(backend);
        await pumpApp(tester, s, size: size, textScale: scale);
        // An overflow is reported as an exception and fails the test by itself.
        for (final tab in ['Control', 'Alerts', 'Routes', 'Live']) {
          await openTab(tester, tab);
          expect(tester.takeException(), isNull, reason: tab);
          expect(find.text('SIMULATION'), findsOneWidget, reason: tab);
        }
        // Scroll through the whole Live tab, so that every tile and card is laid out once.
        final list = find
            .descendant(of: find.byType(LiveScreen), matching: find.byType(Scrollable))
            .first;
        for (final text in ['Vehicles in the network', 'Emergency vehicles', 'Basmane']) {
          await tester.scrollUntilVisible(find.text(text), 120, scrollable: list);
          expect(tester.takeException(), isNull, reason: text);
        }
      });
    }
  }

  testWidgets('an intersection shows a chart with time and units, the phase, no inference time', (
    tester,
  ) async {
    final s = await runningState(FakeBackend());
    s.handleMessage(
      msg('signal', {
        'intersection_id': 'lozan',
        'requested_phase': 'P2',
        'command_mode': 'adaptive',
        'issuer': 'max_pressure',
        'controller': {'mode': 'remote', 'stage': 'green', 'phase_id': 'P2'},
      }),
    );
    await pumpApp(tester, s, size: const Size(412, 1400));
    await tester.scrollUntilVisible(
      find.text('Lozan'),
      200,
      scrollable: find
          .descendant(of: find.byType(LiveScreen), matching: find.byType(Scrollable))
          .first,
    );
    await tester.tap(find.text('Lozan'));
    await tester.pump(const Duration(seconds: 1));
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(HistoryChart), findsOneWidget);
    expect(find.text('Queue length in metres, last 2 min'), findsOneWidget);
    expect(find.text('0 m'), findsWidgets); // axis label with its unit
    final hhmmss = RegExp(r'^\d\d:\d\d:\d\d$');
    expect(
      find.byWidgetPredicate((w) => w is Text && hhmmss.hasMatch(w.data ?? '')),
      findsAtLeast(2), // time axis
    );
    expect(find.text('Phase P2'), findsOneWidget);
    expect(find.text('Decided by: Max-pressure'), findsOneWidget);
    expect(inList('inference'), findsNothing);
    expect(find.text('SIMULATION'), findsOneWidget);
  });

  testWidgets('data without a simulation are marked synthetic', (tester) async {
    final s = await runningState(FakeBackend(), sim: false);
    await pumpApp(tester, s);
    expect(find.text('SYNTHETIC'), findsOneWidget);
    expect(find.text('SIMULATION'), findsNothing);
  });

  testWidgets('a lost connection is said on every tab', (tester) async {
    final s = await runningState(FakeBackend());
    s.connected = false;
    await pumpApp(tester, s);
    for (final tab in ['Map', 'Control', 'Alerts', 'Routes', 'Live']) {
      await openTab(tester, tab);
      expect(find.byKey(const Key('offline')), findsOneWidget, reason: tab);
    }
  });

  testWidgets('an ambulance is sent only after a confirmation', (tester) async {
    final backend = FakeBackend();
    final s = await runningState(backend);
    await pumpApp(tester, s, size: const Size(412, 915));
    await openTab(tester, 'Control');
    await tester.tap(find.byKey(const Key('ambulance')));
    await tester.pump(const Duration(milliseconds: 500));
    expect(backend.commands, isEmpty);
    await tester.tap(find.byKey(const Key('confirm')));
    await tester.pump(const Duration(milliseconds: 500));
    expect(backend.commands.single, {
      'command': 'dispatch_emergency',
      'vehicle_type': 'ambulance',
      'route_id': 'corridor',
    });
    s.handleMessage(
      msg(
        'ai_runtime',
        runtimeJson(
          last: {'command_id': 'cmd-1', 'command': 'dispatch_emergency', 'result': 'applied'},
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 1));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Applied by the simulation.'), findsOneWidget);
    await tester.pump(const Duration(seconds: 10));
  });

  testWidgets('a viewer gets no ambulance button and cannot switch the strategy', (tester) async {
    final backend = FakeBackend()..role = 'viewer';
    final s = await runningState(backend);
    await pumpApp(tester, s, size: const Size(412, 1600));
    await openTab(tester, 'Control');
    expect(find.byKey(const Key('ambulance')), findsNothing);
    await tester.tap(find.byKey(const Key('strategy-fixed_time')), warnIfMissed: false);
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.byType(AlertDialog), findsNothing);
    expect(backend.commands, isEmpty);
  });

  testWidgets('the green wave lists the lights with their ETA', (tester) async {
    final s = await runningState(FakeBackend());
    s.handleMessage(
      msg(
        'log',
        logEvent('w1', 'preemption_started', DateTime.now(), iid: 'basmane', data: {'eta_s': 90}),
      ),
    );
    await pumpApp(tester, s, size: const Size(412, 915));
    await openTab(tester, 'Control');
    expect(inList('arriving in'), findsOneWidget);
    expect(find.text('No light is being pre-cleared.'), findsNothing);
  });

  testWidgets('repeated outages are one row; synthetic ones are hidden in presentation mode', (
    tester,
  ) async {
    final s = await runningState(FakeBackend());
    final t0 = DateTime.now().subtract(const Duration(minutes: 10));
    for (var i = 0; i < 5; i++) {
      s.handleMessage(
        msg(
          'log',
          logEvent(
            'o$i',
            'sensor_offline',
            t0.add(Duration(minutes: i)),
            severity: 'warning',
            data: {'detector_id': 'izum-camera:*', 'synthetic': true},
          ),
        ),
      );
    }
    final settings = englishSettings()..presentation = false;
    await pumpApp(tester, s, settings: settings, size: const Size(412, 1400));
    await openTab(tester, 'Alerts');
    expect(find.text('×5'), findsOneWidget);
    settings.setPresentation(true);
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('×5'), findsNothing);
    expect(find.text('5 synthetic camera messages hidden'), findsOneWidget);
  });

  testWidgets('routes use readable names and the example label', (tester) async {
    final s = await runningState(FakeBackend());
    await pumpApp(tester, s, size: const Size(412, 1400));
    await openTab(tester, 'Routes');
    expect(find.text('EXAMPLE NETWORK'), findsOneWidget);
    expect(find.text('Alsancak – Konak, main road'), findsWidgets);
    expect(inList('alsancak_konak_main'), findsNothing);
  });

  testWidgets('Turkish switches every tab title', (tester) async {
    final s = await runningState(FakeBackend());
    await pumpApp(tester, s, settings: englishSettings()..turkish = true);
    expect(find.text('Canlı'), findsWidgets);
    expect(find.text('SİMÜLASYON'), findsOneWidget);
  });

  testWidgets('backend sign-in: a refused password stays on the form with the reason', (
    tester,
  ) async {
    final backend = FakeBackend()..loginStatus = 401;
    final s = AppState(
      api: ApiClient(baseUrl: 'http://localhost:8000', client: backend.client),
    );
    await pumpApp(tester, s, size: const Size(412, 915));
    await tester.enterText(find.byKey(const Key('user')), 'demo');
    await tester.enterText(find.byKey(const Key('password')), 'wrong');
    await tester.tap(find.byKey(const Key('sign-in')));
    await tester.pump(const Duration(seconds: 1));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('invalid username or password'), findsOneWidget);
    expect(find.byKey(const Key('user')), findsOneWidget);
    expect(s.phase, Phase.idle);
  });

  test('chart steps are round numbers', () {
    expect(niceStep(100), 50);
    expect(niceStep(38), 10);
    expect(niceStep(1200), 500);
    expect(niceStep(0), 1);
  });

  test('BPR percentage', () {
    expect(const Link(id: 'x', t0S: 1, capacityVph: 200, volumeVph: 50).fullPct, 25);
  });
}
