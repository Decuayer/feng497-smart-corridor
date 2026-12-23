import 'package:flutter/material.dart';

/// Shown when the app was built without the Firebase values (see mobile/README.md).
class SetupScreen extends StatelessWidget {
  const SetupScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Setup needed')),
      body: const Padding(
        padding: EdgeInsets.all(20),
        child: SelectableText(
          'This build has no Firebase project configured.\n\n'
          'Run it with:\n\n'
          'flutter run \\\n'
          '  --dart-define=API_URL=http://<server>:8000 \\\n'
          '  --dart-define=FIREBASE_API_KEY=... \\\n'
          '  --dart-define=FIREBASE_APP_ID=... \\\n'
          '  --dart-define=FIREBASE_MESSAGING_SENDER_ID=... \\\n'
          '  --dart-define=FIREBASE_PROJECT_ID=...\n\n'
          'The values are in the Firebase console: Project settings, Your apps. '
          'See mobile/README.md.',
        ),
      ),
    );
  }
}
