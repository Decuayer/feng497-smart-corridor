import 'package:flutter/material.dart';

import '../i18n.dart';

/// Shown when the app was built without the Firebase values (see mobile/README.md).
class SetupScreen extends StatelessWidget {
  const SetupScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t('Setup needed'))),
      body: const SingleChildScrollView(
        padding: EdgeInsets.all(20),
        child: SelectableText(
          'This build has no Firebase project configured.\n\n'
          'Copy dart_defines.example.json to dart_defines.local.json, fill in the values and run:\n\n'
          'flutter run --dart-define-from-file=dart_defines.local.json\n\n'
          'The Firebase values are in the Firebase console: Project settings, Your apps.\n\n'
          'Without Firebase (demo, tests): set "SIGN_IN": "backend" in the same file and sign in '
          'with a user of the backend.\n\n'
          'See mobile/README.md.',
        ),
      ),
    );
  }
}
