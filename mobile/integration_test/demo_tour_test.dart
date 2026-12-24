// Drives every screen on a device or simulator against a running `make demo` and takes
// screenshots. It needs a short-lived access token of an operator (see mobile/README.md):
//
//   flutter drive --driver=test_driver/integration_test.dart \
//     --target=integration_test/demo_tour_test.dart --dart-define-from-file=<file>
//
// Keys of the file: API_URL, DEMO_TOKEN, DEMO_ROLE, and optionally TR, DARK, COMMANDS ("true").
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:smart_corridor/api_client.dart';
import 'package:smart_corridor/app_state.dart';
import 'package:smart_corridor/auth_service.dart';
import 'package:smart_corridor/config.dart';
import 'package:smart_corridor/main.dart';
import 'package:smart_corridor/models.dart';
import 'package:smart_corridor/screens/live_screen.dart';
import 'package:smart_corridor/settings.dart';

const _token = String.fromEnvironment('DEMO_TOKEN');
const _role = String.fromEnvironment('DEMO_ROLE', defaultValue: 'operator');
const _tr = bool.fromEnvironment('TR');
const _dark = bool.fromEnvironment('DARK');
const _commands = bool.fromEnvironment('COMMANDS');

/// The sign-in form has its own widget test; here the token stands for a finished sign-in.
class _TokenClient extends ApiClient {
  _TokenClient() : super(baseUrl: AppConfig.apiUrl);

  @override
  Future<Session> passwordLogin(String username, String password) async =>
      session = const Session(token: _token, username: 'demo', role: _role);
}

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  final variant = '${_tr ? 'tr' : 'en'}-${_dark ? 'dark' : 'light'}';

  testWidgets('tour', (tester) async {
    expect(_token, isNotEmpty, reason: 'DEMO_TOKEN is missing');
    final state = AppState(api: _TokenClient());
    final settings = Settings()
      ..turkish = _tr
      ..themeMode = _dark ? ThemeMode.dark : ThemeMode.light;

    // The app repaints with every message, so pumpAndSettle would never return.
    Future<void> wait(int seconds) async {
      for (var i = 0; i < seconds * 4; i++) {
        await tester.pump(const Duration(milliseconds: 250));
      }
    }

    Future<void> shot(String name) async {
      expect(tester.takeException(), isNull, reason: name);
      await binding.takeScreenshot('$variant-$name');
    }

    Future<void> tab(int index) async {
      await tester.tap(find.byType(NavigationDestination).at(index));
      await wait(2);
    }

    await tester.pumpWidget(CorridorApp(state: state, auth: AuthService(), settings: settings));
    await wait(1);
    await shot('00-login');
    await state.connectWithPassword('', '');
    await wait(8);
    expect(state.phase, Phase.ready, reason: state.error);
    expect(state.connected, isTrue);
    expect(state.runtime?.online, isTrue);
    expect(state.sim, isNotNull);
    await shot('01-live');

    await tester.scrollUntilVisible(
      find.text('Lozan'),
      200,
      scrollable: find
          .descendant(of: find.byType(LiveScreen), matching: find.byType(Scrollable))
          .first,
    );
    await wait(1);
    await shot('02-live-lights');
    await tester.tap(find.text('Lozan'));
    await wait(5);
    await shot('03-intersection');
    await tester.pageBack();
    await wait(1);

    await tab(1);
    await wait(4);
    await shot('04-map');

    await tab(2);
    await shot('05-control');
    if (_commands) {
      await tester.tap(find.byKey(const Key('ambulance')));
      await wait(1);
      await shot('06-ambulance-confirm');
      await tester.tap(find.byKey(const Key('confirm')));
      for (var i = 0; i < 60 && state.preclears.isEmpty; i++) {
        await wait(1);
      }
      expect(state.emergencies, isNotEmpty, reason: 'the ambulance never reached the app');
      expect(state.preclears, isNotEmpty, reason: 'no green wave reached the app');
      await shot('07-green-wave');
      await tab(1);
      await wait(2);
      await shot('08-map-ambulance');
    }

    await tab(3);
    await shot('09-alerts');
    await tab(4);
    await shot('10-routes');

    await tester.tap(find.byKey(const Key('menu')));
    await wait(1);
    await shot('11-menu');
    await tester.tap(find.text(_tr ? 'Ayarlar' : 'Settings'));
    await wait(1);
    await shot('12-settings');
    await tester.pageBack();
    await wait(1);
    await tester.tap(find.byKey(const Key('menu')));
    await wait(1);
    await tester.tap(find.text(_tr ? 'Pilot alanlar' : 'Pilot areas'));
    await wait(4);
    await shot('13-areas');
    state.dispose();
  }, timeout: const Timeout(Duration(minutes: 8)));
}
