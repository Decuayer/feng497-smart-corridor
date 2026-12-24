import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../briefing_tr.dart';
import '../i18n.dart';
import '../models.dart';
import '../settings.dart';
import '../twin.dart';
import '../widgets.dart';

const _kindNames = {
  EventKind.traffic: 'Traffic',
  EventKind.emergency: 'Emergency',
  EventKind.sensors: 'Sensors',
  EventKind.commands: 'Commands',
  EventKind.system: 'System',
};

/// Emergency vehicles, the AI operator briefing and the recent events, repeats in one row.
class AlertsScreen extends StatefulWidget {
  const AlertsScreen({super.key});

  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  bool _onlyProblems = false;
  EventKind? _kind;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final presentation = context.watch<Settings>().presentation;
    final theme = Theme.of(context);
    final hidden = presentation ? s.logs.where(isSyntheticCameraEvent).length : 0;
    final groups = groupEvents(
      s.logs.where(
        (l) =>
            !(presentation && isSyntheticCameraEvent(l)) &&
            (!_onlyProblems || l.isProblem) &&
            (_kind == null || kindOf(l) == _kind),
      ),
    ).take(40).toList();
    return RefreshIndicator(
      onRefresh: s.loadAll,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          SectionTitle(context.t('Emergency vehicles')),
          if (s.emergencies.isEmpty) InfoCard(context.t('No active emergency vehicle.')),
          for (final e in s.emergencies) _EmergencyCard(e: e),
          SectionTitle(context.t('Operator briefing')),
          if (s.briefing == null)
            InfoCard(
              context.t('No briefing yet. The AI writes one from the system log every minute.'),
            )
          else
            _BriefingCard(b: s.briefing!, name: s.lightName),
          SectionTitle(context.t('Recent events')),
          Wrap(
            spacing: 6,
            children: [
              FilterChip(
                label: Text(context.t('Warnings only')),
                selected: _onlyProblems,
                onSelected: (v) => setState(() => _onlyProblems = v),
              ),
              ChoiceChip(
                label: Text(context.t('All')),
                selected: _kind == null,
                onSelected: (_) => setState(() => _kind = null),
              ),
              for (final k in EventKind.values)
                ChoiceChip(
                  label: Text(context.t(_kindNames[k]!)),
                  selected: _kind == k,
                  onSelected: (_) => setState(() => _kind = k),
                ),
            ],
          ),
          if (groups.isEmpty)
            Padding(padding: const EdgeInsets.all(14), child: Text(context.t('Nothing to show.'))),
          for (final g in groups)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                g.newest.isProblem ? Icons.warning_amber : Icons.info_outline,
                size: 20,
                color: severityColor(context, g.newest.severity),
              ),
              title: Text(eventText(g.newest.message, turkish: context.watch<Settings>().turkish)),
              subtitle: Text(
                [
                  if (g.newest.intersectionId != null) s.lightName(g.newest.intersectionId!),
                  g.count == 1
                      ? clock(g.newest.ts)
                      : context.t('{} times, {} to {}', [
                          g.count,
                          clock(g.first),
                          clock(g.newest.ts),
                        ]),
                ].join(' · '),
              ),
              trailing: g.count > 1
                  ? Tag('×${g.count}', color: severityColor(context, g.newest.severity))
                  : null,
            ),
          if (hidden > 0)
            Text(
              context.t('{} synthetic camera messages hidden', [hidden]),
              style: theme.textTheme.bodySmall,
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
    final s = context.watch<AppState>();
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  e.kind == 'fire' ? Icons.fire_truck : Icons.local_hospital,
                  color: badColor(context),
                ),
                const SizedBox(width: 8),
                Expanded(child: Text(e.vehicleId, style: theme.textTheme.titleSmall)),
                Tag(context.t(e.kind), color: badColor(context)),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              e.next.isEmpty
                  ? context.t('No route announced.')
                  : context.t('Next: {}', [e.next.map(s.lightName).join(' → ')]),
            ),
            Text(context.t('Updated {}', [clock(e.ts)]), style: theme.textTheme.bodySmall),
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
    final turkish = context.watch<Settings>().turkish;
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${clock(b.ts)} · '
              '${b.provider == 'template' || b.fallback ? context.t('written from a template') : context.t('written by {}', [b.provider])}',
              style: theme.textTheme.labelMedium,
            ),
            const SizedBox(height: 4),
            Text(briefingText(b.summary, turkish: turkish)),
            for (final a in b.alerts)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.warning_amber, size: 18, color: severityColor(context, a.severity)),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        '${a.intersectionId == null ? '' : '${name(a.intersectionId!)}: '}'
                        '${briefingText(a.text, turkish: turkish)} (${a.timeRange})',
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
