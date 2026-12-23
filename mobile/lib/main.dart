import 'package:firebase_auth/firebase_auth.dart' show User;
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api_client.dart';
import 'app_state.dart';
import 'auth_service.dart';
import 'config.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/setup_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  if (!AppConfig.firebaseConfigured) {
    runApp(const MaterialApp(home: SetupScreen()));
    return;
  }
  await Firebase.initializeApp(
    options: const FirebaseOptions(
      apiKey: AppConfig.firebaseApiKey,
      appId: AppConfig.firebaseAppId,
      messagingSenderId: AppConfig.firebaseSenderId,
      projectId: AppConfig.firebaseProjectId,
    ),
  );

  final prefs = await SharedPreferences.getInstance();
  final auth = AuthService();
  final state = AppState(
    api: ApiClient(baseUrl: AppConfig.apiUrl),
    idToken: ({bool force = false}) => auth.idToken(force: force),
    prefs: prefs,
  );

  runApp(
    MultiProvider(
      providers: [
        Provider<AuthService>.value(value: auth),
        ChangeNotifierProvider<AppState>.value(value: state),
      ],
      child: const CorridorApp(),
    ),
  );
}

class CorridorApp extends StatelessWidget {
  const CorridorApp({super.key});

  @override
  Widget build(BuildContext context) {
    const seed = Color(0xFF0B6E99);
    return MaterialApp(
      title: 'Izmir Corridor',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: seed, useMaterial3: true),
      darkTheme: ThemeData(
        colorSchemeSeed: seed,
        brightness: Brightness.dark,
        useMaterial3: true,
      ),
      home: const Gate(),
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

class BackendGate extends StatelessWidget {
  const BackendGate({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    if (s.phase == Phase.idle) {
      WidgetsBinding.instance.addPostFrameCallback((_) => context.read<AppState>().connect());
    }
    switch (s.phase) {
      case Phase.ready:
        return const HomeShell();
      case Phase.failed:
        return ConnectFailedScreen(message: s.error ?? 'Could not connect.');
      case Phase.idle:
      case Phase.connecting:
        return const Scaffold(
          body: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                CircularProgressIndicator(),
                SizedBox(height: 16),
                Text('Connecting to the corridor server...'),
              ],
            ),
          ),
        );
    }
  }
}
