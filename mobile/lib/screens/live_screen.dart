import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../models.dart';
import '../widgets.dart';
import 'intersection_screen.dart';

/// KPI tiles and one card per intersection with its approach queues.
class LiveScreen extends StatelessWidget {
  const LiveScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final m = s.metrics;
    final views = s.sortedViews;
    return RefreshIndicator(
      onRefresh: s.loadAll,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 8,
            crossAxisSpacing: 8,
            childAspectRatio: 2.1,
            children: [
              KpiTile(
                label: 'Intersections online',
                value: '${m.online}/${m.intersections}',
                hint: '${m.stale} stale, ${m.offline} offline',
                color: m.offline > 0 ? statusColor('offline') : null,
              ),
              KpiTile(
                label: 'Avg queue (pilots)',
                value: '${m.avgTotalQueueM.toStringAsFixed(0)} m',
                hint: 'sum over approaches',
              ),
              KpiTile(
                label: 'Active emergencies',
                value: '${m.activeEmergencies}',
                color: m.activeEmergencies > 0 ? statusColor('offline') : null,
              ),
              KpiTile(
                label: 'Messages',
                value: '${m.messagesIngested}',
                hint: '${m.messagesRejected} rejected',
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (views.isEmpty)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: Text('Waiting for telemetry...')),
            ),
          for (final v in views) _IntersectionCard(view: v),
        ],
      ),
    );
  }
}

class _IntersectionCard extends StatelessWidget {
  const _IntersectionCard({required this.view});
  final IntersectionView view;

  @override
  Widget build(BuildContext context) {
    final s = context.read<AppState>();
    final theme = Theme.of(context);
    final arms = view.sortedApproaches;
    final maxQ = arms.fold<double>(60, (a, k) {
      final q = view.approaches[k]!.queueLengthM;
      return q > a ? q : a;
    });
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => IntersectionScreen(iid: view.id)),
        ),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      s.lightName(view.id),
                      style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                    ),
                  ),
                  StatusChip(view.status),
                ],
              ),
              Text('Total queue ${view.totalQueueM.toStringAsFixed(0)} m', style: theme.textTheme.bodySmall),
              const SizedBox(height: 8),
              for (final a in arms)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 2),
                  child: Row(
                    children: [
                      SizedBox(width: 34, child: Text(a, style: theme.textTheme.labelMedium)),
                      Expanded(
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            minHeight: 8,
                            value: (view.approaches[a]!.queueLengthM / maxQ).clamp(0.0, 1.0),
                            color: queueColor(view.approaches[a]!.queueLengthM),
                          ),
                        ),
                      ),
                      SizedBox(
                        width: 56,
                        child: Text(
                          '${view.approaches[a]!.queueLengthM.toStringAsFixed(0)} m',
                          textAlign: TextAlign.right,
                          style: theme.textTheme.labelMedium,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
