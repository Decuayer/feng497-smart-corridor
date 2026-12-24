import 'package:flutter/foundation.dart';

/// How people sign in. Firebase is the default; `backend` uses the backend's own users
/// (`POST /auth/login`), for demos and tests without a Firebase project or internet access.
enum SignIn { firebase, backend }

/// Build-time settings, passed with `--dart-define-from-file=dart_defines.local.json` or
/// `--dart-define=NAME=value` (see README). Nothing secret lives in the repo.
class AppConfig {
  /// Backend base URL. 10.0.2.2 is the host PC seen from the Android emulator.
  static const String apiUrl = String.fromEnvironment(
    'API_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
  static const String apiPrefix = '/api/v1';

  static const String _signIn = String.fromEnvironment('SIGN_IN', defaultValue: 'firebase');
  static SignIn get signIn => _signIn == 'backend' ? SignIn.backend : SignIn.firebase;

  static const String firebaseApiKey = String.fromEnvironment('FIREBASE_API_KEY');
  static const String firebaseAppId = String.fromEnvironment('FIREBASE_APP_ID');
  static const String firebaseSenderId = String.fromEnvironment('FIREBASE_MESSAGING_SENDER_ID');
  static const String firebaseProjectId = String.fromEnvironment('FIREBASE_PROJECT_ID');

  static bool get firebaseConfigured =>
      firebaseApiKey.isNotEmpty &&
      firebaseAppId.isNotEmpty &&
      firebaseSenderId.isNotEmpty &&
      firebaseProjectId.isNotEmpty;
}

/// Why this backend address may not be used, or null. A release build talks HTTPS only: the
/// platform settings alone do not enforce that, because Dart opens its own sockets.
String? serverUrlProblem(String url, {bool release = kReleaseMode}) {
  final u = Uri.tryParse(url.trim());
  if (u == null || u.host.isEmpty || (u.scheme != 'http' && u.scheme != 'https')) {
    return 'Enter an address like https://corridor.example.com';
  }
  if (release && u.scheme != 'https') return 'This build only connects over https://';
  return null;
}
