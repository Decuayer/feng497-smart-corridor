import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../auth_service.dart';
import '../i18n.dart';
import '../widgets.dart';
import 'alerts_screen.dart';
import 'areas_screen.dart';
import 'control_screen.dart';
import 'live_screen.dart';
import 'map_screen.dart';
import 'routes_screen.dart';
import 'settings_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;

  static const _titles = ['Live', 'Map', 'Control', 'Alerts', 'Routes'];

  void _signOut() {
    final state = context.read<AppState>();
    // Firebase: the Gate drops the backend session as soon as the Firebase user is gone.
    state.usesFirebase ? context.read<AuthService>().signOut() : state.signOut();
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t(_titles[_tab])),
        actions: [
          Tooltip(
            message: context.t(s.connected ? 'Connected' : 'Offline. Reconnecting…'),
            child: Icon(
              s.connected ? Icons.cloud_done_outlined : Icons.cloud_off_outlined,
              size: 20,
              color: statusColor(context, s.connected ? 'online' : 'offline'),
            ),
          ),
          PopupMenuButton<String>(
            key: const Key('menu'),
            onSelected: (v) => switch (v) {
              'out' => _signOut(),
              'areas' => Navigator.of(
                context,
              ).push(MaterialPageRoute<void>(builder: (_) => const AreasScreen())),
              _ => Navigator.of(
                context,
              ).push(MaterialPageRoute<void>(builder: (_) => const SettingsScreen())),
            },
            itemBuilder: (_) => [
              PopupMenuItem(
                enabled: false,
                child: Text(
                  '${s.session?.username ?? ''}\n'
                  '${context.tr('Role: {}', [context.tr(s.session?.role ?? '')])}\n'
                  '${s.serverUrl}',
                ),
              ),
              PopupMenuItem(value: 'areas', child: Text(context.tr('Pilot areas'))),
              PopupMenuItem(value: 'settings', child: Text(context.tr('Settings'))),
              PopupMenuItem(value: 'out', child: Text(context.tr('Sign out'))),
            ],
          ),
        ],
      ),
      body: Column(
        children: [
          const ProvenanceBar(),
          Expanded(
            child: IndexedStack(
              index: _tab,
              children: const [
                LiveScreen(),
                MapScreen(),
                ControlScreen(),
                AlertsScreen(),
                RoutesScreen(),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.speed), label: context.t('Live')),
          NavigationDestination(icon: const Icon(Icons.map_outlined), label: context.t('Map')),
          NavigationDestination(icon: const Icon(Icons.tune), label: context.t('Control')),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: s.emergencies.isNotEmpty,
              label: Text('${s.emergencies.length}'),
              child: const Icon(Icons.notifications_outlined),
            ),
            label: context.t('Alerts'),
          ),
          NavigationDestination(icon: const Icon(Icons.alt_route), label: context.t('Routes')),
        ],
      ),
    );
  }
}
