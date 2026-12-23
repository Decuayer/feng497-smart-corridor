import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../auth_service.dart';
import '../widgets.dart';
import 'alerts_screen.dart';
import 'live_screen.dart';
import 'map_screen.dart';
import 'routes_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;

  static const _titles = ['Live', 'Map', 'Alerts', 'Routes'];

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final role = s.session?.role ?? '';
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          Tooltip(
            message: s.connected ? 'Live' : 'Reconnecting...',
            child: Icon(Icons.circle, size: 12, color: s.connected ? statusColor('online') : statusColor('stale')),
          ),
          PopupMenuButton<String>(
            onSelected: (v) {
              if (v == 'out') {
                context.read<AuthService>().signOut();
              }
            },
            itemBuilder: (_) => [
              PopupMenuItem(
                enabled: false,
                child: Text('${s.session?.username ?? ''}\nrole: $role\n${s.serverUrl}'),
              ),
              const PopupMenuItem(value: 'out', child: Text('Sign out')),
            ],
          ),
        ],
      ),
      body: IndexedStack(
        index: _tab,
        children: const [LiveScreen(), MapScreen(), AlertsScreen(), RoutesScreen()],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: [
          const NavigationDestination(icon: Icon(Icons.speed), label: 'Live'),
          const NavigationDestination(icon: Icon(Icons.map_outlined), label: 'Map'),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: s.emergencies.isNotEmpty,
              label: Text('${s.emergencies.length}'),
              child: const Icon(Icons.notifications_outlined),
            ),
            label: 'Alerts',
          ),
          const NavigationDestination(icon: Icon(Icons.alt_route), label: 'Routes'),
        ],
      ),
    );
  }
}
