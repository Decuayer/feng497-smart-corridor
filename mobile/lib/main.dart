import 'package:firebase_auth/firebase_auth.dart' show User;
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api_client.dart';
import 'app_state.dart';
import 'auth_service.dart';
import 'config.dart';
import 'i18n.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/setup_screen.dart';
import 'settings.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final prefs = await SharedPreferences.getInstance();
  final settings = Settings(prefs);
  final firebase = AppConfig.signIn == SignIn.firebase;

  if (firebase && !AppConfig.firebaseConfigured) {
    runApp(
      ChangeNotifierProvider.value(
        value: settings,
        child: const MaterialApp(home: SetupScreen()),
      ),
    );
    return;
  }
  if (firebase) {
    await Firebase.initializeApp(
      options: const FirebaseOptions(
        apiKey: AppConfig.firebaseApiKey,
        appId: AppConfig.firebaseAppId,
        messagingSenderId: AppConfig.firebaseSenderId,
        projectId: AppConfig.firebaseProjectId,
      ),
    );
  }

  final auth = AuthService();
  final state = AppState(
    api: ApiClient(baseUrl: AppConfig.apiUrl),
    idToken: firebase ? ({bool force = false}) => auth.idToken(force: force) : null,
    prefs: prefs,
  );
  runApp(CorridorApp(state: state, auth: auth, settings: settings));
}

class CorridorApp extends StatelessWidget {
  const CorridorApp({super.key, required this.state, required this.auth, required this.settings});

  final AppState state;
  final AuthService auth;
  final Settings settings;

  @override
  Widget build(BuildContext context) {
    const seed = Color(0xFF0B6E99);
    ThemeData theme(Brightness b) => ThemeData(colorSchemeSeed: seed, brightness: b);
    return MultiProvider(
      providers: [
        Provider<AuthService>.value(value: auth),
        ChangeNotifierProvider<AppState>.value(value: state),
        ChangeNotifierProvider<Settings>.value(value: settings),
      ],
      builder: (context, _) => MaterialApp(
        title: 'Smart Corridor',
        debugShowCheckedModeBanner: false,
        theme: theme(Brightness.light),
        darkTheme: theme(Brightness.dark),
        themeMode: context.watch<Settings>().themeMode,
        home: state.usesFirebase ? const Gate() : const BackendGate(),
      ),
    );
  }
}

/// Firebase signed out -> login; signed in but email unverified -> verify; verified -> the
/// backend exchange, then the app.
class Gate extends StatelessWidget {
  const Gate({super.key});

  @override
  Widget build(BuildContext context) {
    final auth = context.read<AuthService>();
    return StreamBuilder<User?>(
      stream: auth.changes,
      initialData: auth.currentUser,
      builder: (context, snap) {
        final user = snap.data;
        if (user == null) {
          // Signed out of Firebase: drop any backend session too.
          final s = context.read<AppState>();
          if (s.phase != Phase.idle) {
            WidgetsBinding.instance.addPostFrameCallback((_) => s.signOut());
          }
          return const LoginScreen();
        }
        if (!user.emailVerified) return const VerifyScreen();
        return const BackendGate();
      },
    );
  }
}

/// The backend session: with Firebase it is exchanged at once, otherwise the login form asks.
class BackendGate extends StatelessWidget {
  const BackendGate({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    if (s.phase == Phase.ready) return const HomeShell();
    if (!s.usesFirebase) return const LoginScreen(); // keeps its text fields while connecting
    if (s.phase == Phase.failed) {
      return ConnectFailedScreen(message: s.error ?? 'Could not connect.');
    }
    if (s.phase == Phase.idle) {
      WidgetsBinding.instance.addPostFrameCallback((_) => context.read<AppState>().connect());
    }
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircularProgressIndicator(),
            const SizedBox(height: 16),
            Text(context.t('Connecting to the corridor server…')),
          ],
        ),
      ),
    );
  }
}
