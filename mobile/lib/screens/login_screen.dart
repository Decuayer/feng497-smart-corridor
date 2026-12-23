import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../auth_service.dart';

/// Firebase email + password sign-in, with account creation and password reset.
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  late final TextEditingController _server;
  bool _busy = false;
  bool _showServer = false;
  String? _message;
  bool _isError = false;

  @override
  void initState() {
    super.initState();
    _server = TextEditingController(text: context.read<AppState>().serverUrl);
  }

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    _server.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action, {String? ok}) async {
    context.read<AppState>().setServerUrl(_server.text);
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await action();
      if (mounted && ok != null) setState(() => _message = ok);
      _isError = false;
    } catch (e) {
      _isError = true;
      if (mounted) setState(() => _message = AuthService.describe(e));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.read<AuthService>();
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(Icons.traffic, size: 56, color: theme.colorScheme.primary),
                  const SizedBox(height: 12),
                  Text(
                    'Izmir Smart Corridor',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  Text(
                    'Operator app',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 24),
                  TextField(
                    controller: _email,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.email],
                    decoration: const InputDecoration(
                      labelText: 'Email',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _password,
                    obscureText: true,
                    autofillHints: const [AutofillHints.password],
                    decoration: const InputDecoration(
                      labelText: 'Password',
                      border: OutlineInputBorder(),
                    ),
                    onSubmitted: (_) => _busy
                        ? null
                        : _run(() => auth.signIn(_email.text, _password.text)),
                  ),
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: _busy ? null : () => _run(() => auth.signIn(_email.text, _password.text)),
                    child: _busy
                        ? const SizedBox(
                            height: 18,
                            width: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Text('Sign in'),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      TextButton(
                        onPressed: _busy
                            ? null
                            : () => _run(() => auth.register(_email.text, _password.text)),
                        child: const Text('Create account'),
                      ),
                      TextButton(
                        onPressed: _busy
                            ? null
                            : () => _run(
                                  () => auth.resetPassword(_email.text),
                                  ok: 'If the account exists, a reset email is on its way.',
                                ),
                        child: const Text('Forgot password'),
                      ),
                    ],
                  ),
                  if (_message != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        _message!,
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          color: _isError ? theme.colorScheme.error : theme.colorScheme.primary,
                        ),
                      ),
                    ),
                  const SizedBox(height: 16),
                  TextButton.icon(
                    onPressed: () => setState(() => _showServer = !_showServer),
                    icon: const Icon(Icons.dns_outlined),
                    label: Text(_showServer ? 'Hide server' : 'Server'),
                  ),
                  if (_showServer)
                    TextField(
                      controller: _server,
                      keyboardType: TextInputType.url,
                      decoration: const InputDecoration(
                        labelText: 'Backend URL',
                        helperText: 'Emulator: http://10.0.2.2:8000. Phone: http://<PC IP>:8000',
                        border: OutlineInputBorder(),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The backend only accepts verified emails, so a new account must confirm its address first.
class VerifyScreen extends StatefulWidget {
  const VerifyScreen({super.key});

  @override
  State<VerifyScreen> createState() => _VerifyScreenState();
}

class _VerifyScreenState extends State<VerifyScreen> {
  bool _busy = false;
  String? _message;

  Future<void> _check() async {
    final auth = context.read<AuthService>();
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final ok = await auth.checkVerified();
      if (!mounted) return;
      // userChanges() fires after reload(), so the Gate moves on by itself when verified.
      if (!ok) setState(() => _message = 'Not verified yet. Open the link in the email first.');
    } catch (e) {
      if (mounted) setState(() => _message = AuthService.describe(e));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.read<AuthService>();
    return Scaffold(
      appBar: AppBar(title: const Text('Verify your email')),
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'We sent a link to ${auth.currentUser?.email ?? 'your email'}. '
              'Open it, then come back and continue. Only verified accounts that an '
              'administrator has allowed can use the corridor data.',
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _busy ? null : _check,
              child: const Text('I verified, continue'),
            ),
            TextButton(
              onPressed: _busy
                  ? null
                  : () async {
                      try {
                        await auth.sendVerification();
                        if (mounted) setState(() => _message = 'Email sent again.');
                      } catch (e) {
                        if (mounted) setState(() => _message = AuthService.describe(e));
                      }
                    },
              child: const Text('Send the email again'),
            ),
            TextButton(onPressed: auth.signOut, child: const Text('Use another account')),
            if (_message != null) Text(_message!, textAlign: TextAlign.center),
          ],
        ),
      ),
    );
  }
}

/// Firebase sign-in worked but the backend said no (not on the allowlist, server down, ...).
class ConnectFailedScreen extends StatelessWidget {
  const ConnectFailedScreen({super.key, required this.message});
  final String message;

  @override
  Widget build(BuildContext context) {
    final state = context.read<AppState>();
    final auth = context.read<AuthService>();
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(Icons.cloud_off, size: 48),
              const SizedBox(height: 12),
              Text(message, textAlign: TextAlign.center),
              const SizedBox(height: 4),
              Text(
                'Server: ${state.serverUrl}',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 20),
              FilledButton(onPressed: state.connect, child: const Text('Try again')),
              TextButton(onPressed: () => _editServer(context, state), child: const Text('Change server')),
              TextButton(onPressed: auth.signOut, child: const Text('Sign out')),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _editServer(BuildContext context, AppState state) async {
    final c = TextEditingController(text: state.serverUrl);
    final url = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Backend URL'),
        content: TextField(controller: c, keyboardType: TextInputType.url),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, c.text), child: const Text('Save')),
        ],
      ),
    );
    c.dispose();
    if (url != null && url.trim().isNotEmpty) {
      state.setServerUrl(url);
      await state.connect();
    }
  }
}
