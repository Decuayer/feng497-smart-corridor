// The phone's part of the walkthrough video (scripts/record_walkthrough.py), against `make demo`.
// It shows the live screen until somebody sets the simulation to double speed on the dashboard,
// then sends an ambulance and follows its green wave. Keys: see demo_tour_test.dart.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:smart_corridor/api_client.dart';
import 'package:smart_corridor/app_state.dart';
import 'package:smart_corridor/auth_service.dart';
import 'package:smart_corridor/config.dart';
import 'package:smart_corridor/main.dart';
import 'package:smart_corridor/models.dart';
import 'package:smart_corridor/settings.dart';

const _token = String.fromEnvironment('DEMO_TOKEN');

class _TokenClient extends ApiClient {
  _TokenClient() : super(baseUrl: AppConfig.apiUrl);

  @override
  Future<Session> passwordLogin(String username, String password) async =>
      session = const Session(token: _token, username: 'demo', role: 'operator');
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('ambulance from the phone', (tester) async {
    final state = AppState(api: _TokenClient());

    Future<void> wait(int seconds) async {
      for (var i = 0; i < seconds * 10; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
    }

    Future<void> until(bool Function() done, int seconds, String reason) async {
      for (var i = 0; i < seconds && !done(); i++) {
        await wait(1);
      }
      expect(done(), isTrue, reason: reason);
    }

    await tester.pumpWidget(
      CorridorApp(state: state, auth: AuthService(), settings: Settings()..turkish = true),
    );
    await state.connectWithPassword('', '');
    await until(() => state.sim != null && (state.runtime?.online ?? false), 60, 'no simulation');
    debugPrint('PHONE READY');
    await until(() => state.runtime?.speed == 2, 300, 'the dashboard never changed the speed');
    await tester.tap(find.byType(NavigationDestination).at(2));
    await wait(3);
    await tester.tap(find.byKey(const Key('ambulance')));
    await wait(3);
    await tester.tap(find.byKey(const Key('confirm')));
    debugPrint('PHONE SENT');
    await until(() => state.preclears.isNotEmpty, 90, 'no green wave reached the app');
    debugPrint('PHONE WAVE');
    await wait(14);
    await tester.tap(find.byType(NavigationDestination).at(1));
    await wait(16);
    debugPrint('PHONE DONE');
    state.dispose();
  }, timeout: const Timeout(Duration(minutes: 10)));
}
