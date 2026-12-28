import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api_client.dart';
import '../app_state.dart';
import '../auth_service.dart';
import '../i18n.dart';

/// Sign-in: Firebase email + password (with account creation and password reset), or a backend
/// user when the app was built with SIGN_IN=backend.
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
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      context.read<AppState>().setServerUrl(_server.text);
      await action();
      if (mounted && ok != null) setState(() => _message = context.tr(ok));
      _isError = false;
    } catch (e) {
      _isError = true;
      if (mounted) setState(() => _message = AuthService.describe(e));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final firebase = state.usesFirebase;
    final theme = Theme.of(context);
    void signIn() => _run(
      () => firebase
          ? context.read<AuthService>().signIn(_email.text, _password.text)
          : state.connectWithPassword(_email.text, _password.text),
    );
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
                    context.t('Izmir Smart Corridor'),
                    textAlign: TextAlign.center,
                    style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  Text(
                    context.t('Operator app'),
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 24),
                  TextField(
                    controller: _email,
                    key: const Key('user'),
                    autocorrect: false,
                    keyboardType: firebase ? TextInputType.emailAddress : TextInputType.text,
                    autofillHints: [firebase ? AutofillHints.email : AutofillHints.username],
                    decoration: InputDecoration(
                      labelText: context.t(firebase ? 'Email' : 'User name'),
                      border: const OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _password,
                    key: const Key('password'),
                    obscureText: true,
                    autofillHints: const [AutofillHints.password],
                    decoration: InputDecoration(
                      labelText: context.t('Password'),
                      border: const OutlineInputBorder(),
                    ),
                    onSubmitted: (_) => _busy ? null : signIn(),
                  ),
                  const SizedBox(height: 16),
                  FilledButton(
                    key: const Key('sign-in'),
                    onPressed: _busy ? null : signIn,
                    child: _busy
                        ? const SizedBox(
                            height: 18,
                            width: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Text(context.t('Sign in')),
                  ),
                  const SizedBox(height: 8),
                  if (firebase)
                    Wrap(
                      alignment: WrapAlignment.spaceBetween,
                      children: [
                        TextButton(
                          onPressed: _busy
                              ? null
                              : () => _run(
                                  () => context.read<AuthService>().register(
                                    _email.text,
                                    _password.text,
                                  ),
                                ),
                          child: Text(context.t('Create account')),
                        ),
                        TextButton(
                          onPressed: _busy
                              ? null
                              : () => _run(
                                  () => context.read<AuthService>().resetPassword(_email.text),
                                  ok: 'If the account exists, a reset email is on its way.',
                                ),
                          child: Text(context.t('Forgot password')),
                        ),
                      ],
                    )
                  else
                    Text(
                      context.t('Demo sign-in with a backend user (no Firebase).'),
                      textAlign: TextAlign.center,
                      style: theme.textTheme.bodySmall,
                    ),
                  if (state.error != null && _message == null)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        context.t(state.error!),
                        textAlign: TextAlign.center,
                        style: TextStyle(color: theme.colorScheme.error),
                      ),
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
                    label: Text(context.t(_showServer ? 'Hide server' : 'Server')),
                  ),
                  if (_showServer)
                    TextField(
                      controller: _server,
                      keyboardType: TextInputType.url,
                      decoration: InputDecoration(
                        labelText: context.t('Backend URL'),
                        helperText: 'Android: http://10.0.2.2:8000, iOS: http://localhost:8000',
                        border: const OutlineInputBorder(),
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
      if (!ok) {
        setState(
          () => _message = context.tr('Not verified yet. Open the link in the email first.'),
        );
      }
    } catch (e) {
      if (mounted) setState(() => _message = AuthService.describe(e));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.read<AuthService>();
    return Scaffold(
      appBar: AppBar(title: Text(context.t('Verify your email'))),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              context.t(
                'We sent a link to {}. Open it, then come back and continue. Only verified accounts that an administrator has allowed can use the corridor data.',
                [auth.currentUser?.email ?? '-'],
              ),
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _busy ? null : _check,
              child: Text(context.t('I verified, continue')),
            ),
            TextButton(
              onPressed: _busy
                  ? null
                  : () async {
                      try {
                        await auth.sendVerification();
                        if (mounted) setState(() => _message = context.tr('Email sent again.'));
                      } catch (e) {
                        if (mounted) setState(() => _message = AuthService.describe(e));
                      }
                    },
              child: Text(context.t('Send the email again')),
            ),
            TextButton(onPressed: auth.signOut, child: Text(context.t('Use another account'))),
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
              Text(context.t(message), textAlign: TextAlign.center),
              const SizedBox(height: 4),
              Text(
                context.t('Server: {}', [state.serverUrl]),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 20),
              FilledButton(onPressed: state.connect, child: Text(context.t('Try again'))),
              TextButton(
                onPressed: () => _editServer(context, state),
                child: Text(context.t('Change server')),
              ),
              TextButton(onPressed: auth.signOut, child: Text(context.t('Sign out'))),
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
        title: Text(ctx.tr('Backend URL')),
        content: TextField(controller: c, keyboardType: TextInputType.url),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(ctx.tr('Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, c.text), child: Text(ctx.tr('Save'))),
        ],
      ),
    );
    c.dispose();
    if (url != null && url.trim().isNotEmpty) {
      try {
        state.setServerUrl(url);
        await state.connect();
      } on ApiException catch (e) {
        if (context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
        }
      }
    }
  }
}
