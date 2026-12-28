import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/screens/areas_screen.dart';

import 'fakes.dart';

void main() {
  for (final scale in [1.0, 2.0]) {
    testWidgets('a pilot area is shown as recorded simulation, text ×$scale', (tester) async {
      final s = await runningState(FakeBackend());
      await pumpApp(tester, s, size: Size(360, 1800 * scale), textScale: scale);
      await tester.tap(find.byKey(const Key('menu')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Pilot areas'));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      final screen = find.byType(AreasScreen);
      Finder on(String text) => find.descendant(of: screen, matching: find.textContaining(text));
      expect(on('RECORDED SIMULATION'), findsOneWidget);
      expect(on('no count exists'), findsOneWidget);
      expect(on('against the fixed plans: -25.0 % (±5.0)'), findsOneWidget);
      // +2 % ± 5 is not reported as a change
      expect(on('no clear difference from the fixed plans'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
