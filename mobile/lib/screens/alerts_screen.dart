import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../models.dart';
import '../widgets.dart';

/// Emergency vehicles, the AI operator briefing and the recent system events.
class AlertsScreen extends StatefulWidget {
  const AlertsScreen({super.key});

  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  bool _onlyProblems = true;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final theme = Theme.of(context);
    final logs = s.logs
        .where((l) => !_onlyProblems || const {'warning', 'error', 'critical'}.contains(l.severity))
        .take(40)
        .toList();
    return RefreshIndicator(
      onRefresh: s.loadAll,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Text('Emergency vehicles', style: theme.textTheme.titleMedium),
          const SizedBox(height: 6),
          if (s.emergencies.isEmpty)
            const Card(child: Padding(padding: EdgeInsets.all(14), child: Text('No active emergency vehicle.'))),
          for (final e in s.emergencies) _EmergencyCard(e: e),
          const SizedBox(height: 16),
          Text('Operator briefing', style: theme.textTheme.titleMedium),
          const SizedBox(height: 6),
          if (s.briefing == null)
            const Card(child: Padding(padding: EdgeInsets.all(14), child: Text('No briefing yet. The AI module publishes one from the system logs.')))
          else
            _BriefingCard(b: s.briefing!, name: s.lightName),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(child: Text('Recent events', style: theme.textTheme.titleMedium)),
              FilterChip(
                label: const Text('Warnings only'),
                selected: _onlyProblems,
                onSelected: (v) => setState(() => _onlyProblems = v),
              ),
            ],
          ),
          if (logs.isEmpty) const Padding(padding: EdgeInsets.all(14), child: Text('Nothing to show.')),
          for (final l in logs)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.circle, size: 10, color: severityColor(l.severity)),
              title: Text(l.message),
              subtitle: Text('${clock(l.ts)} · ${l.component} · ${l.eventType}'),
            ),
        ],
      ),
    );
  }
}

class _EmergencyCard extends StatelessWidget {
  const _EmergencyCard({required this.e});
  final Emergency e;

  @override
  Widget build(BuildContext context) {
    final s = context.read<AppState>();
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(e.kind == 'fire' ? Icons.fire_truck : Icons.local_hospital, color: statusColor('offline')),
                const SizedBox(width: 8),
                Expanded(child: Text(e.vehicleId, style: theme.textTheme.titleSmall)),
                Chip(label: Text(e.kind), visualDensity: VisualDensity.compact),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              e.next.isEmpty
                  ? 'No route announced.'
                  : 'Next: ${e.next.map(s.lightName).join(' → ')}',
            ),
            Text('Updated ${clock(e.ts)}', style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _BriefingCard extends StatelessWidget {
  const _BriefingCard({required this.b, required this.name});
  final Briefing b;
  final String Function(String) name;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(clock(b.ts), style: theme.textTheme.labelMedium),
                const Spacer(),
                Chip(
                  label: Text(b.fallback ? 'template (fallback)' : b.provider),
                  visualDensity: VisualDensity.compact,
                ),
              ],
            ),
            Text(b.summary),
            for (final a in b.alerts)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.warning_amber, size: 18, color: severityColor(a.severity)),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        '${a.intersectionId == null ? '' : '${name(a.intersectionId!)}: '}${a.text} (${a.timeRange})',
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
