import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../i18n.dart';
import '../models.dart';
import '../twin.dart';
import '../widgets.dart';
import 'cameras_screen.dart';
import 'intersection_screen.dart';

/// What runs, the network in numbers, and one card per intersection with its approach queues.
class LiveScreen extends StatelessWidget {
  const LiveScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final m = s.metrics;
    final sim = s.sim;
    final views = s.sortedViews;
    final critical = sim?.criticalVehicles;
    return RefreshIndicator(
      onRefresh: s.loadAll,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          if (s.runtime != null) _RuntimeCard(r: s.runtime!),
          KpiGrid(
            tiles: [
              if (sim != null) ...[
                KpiTile(
                  label: context.t('Vehicles in the network'),
                  value: count(sim.vehicles),
                  hint: critical == null ? null : context.t('of {} critical', [count(critical)]),
                  color: critical != null && sim.vehicles > critical ? badColor(context) : null,
                ),
                KpiTile(
                  label: context.t('Network speed'),
                  value: '${sim.speedKmh.toStringAsFixed(0)} km/h',
                  hint: context.t('stops included'),
                ),
                KpiTile(
                  label: context.t('Total delay so far'),
                  value: count(sim.delayVehH),
                  hint: context.t('vehicle-hours, this run'),
                ),
                KpiTile(
                  label: context.t('Waiting to enter'),
                  value: count(sim.waitingOutside),
                  hint: context.t(
                    sim.waitingOutside > 0 ? 'queues reach the edge of the map' : 'no backlog',
                  ),
                  color: sim.waitingOutside > 100 ? warnColor(context) : null,
                ),
                KpiTile(
                  label: context.t('Lights with spillback'),
                  value: '${sim.spillbackLights}',
                  hint: context.t('of {} lights', [sim.lights.length]),
                  color: sim.spillbackLights > 0 ? badColor(context) : null,
                ),
              ],
              KpiTile(
                label: context.t('Average queue (pilots)'),
                value: '${m.avgTotalQueueM.toStringAsFixed(0)} m',
                hint: context.t('sum over approaches'),
              ),
              KpiTile(
                label: context.t('Lights online'),
                value: '${m.online}/${m.intersections}',
                hint: context.t('{} stale, {} offline', [m.stale, m.offline]),
                color: m.offline > 0 ? badColor(context) : null,
              ),
              KpiTile(
                label: context.t('Emergency vehicles'),
                value: '${s.emergencies.length}',
                color: s.emergencies.isNotEmpty ? badColor(context) : null,
              ),
            ],
          ),
          if (s.cameras.isNotEmpty) _CamerasCard(cameras: s.cameras),
          SectionTitle(context.t('Intersections')),
          if (views.isEmpty) InfoCard(context.t('Waiting for telemetry…')),
          for (final v in views) _IntersectionCard(view: v),
        ],
      ),
    );
  }
}

class _RuntimeCard extends StatelessWidget {
  const _RuntimeCard({required this.r});
  final AiRuntime r;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    Widget row(String label, String value) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(flex: 2, child: Text(label, style: theme.textTheme.labelMedium)),
          Expanded(
            flex: 5,
            child: Text(value, style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            row(
              context.t('Strategy'),
              context.t(controllerNames[r.controller] ?? prettyId(r.controller)),
            ),
            row(context.t('Scenario'), context.t(scenarioName(r.scenario))),
            Text(
              '${context.t('Demand {} %', [r.demandPct])} · '
              '${context.t('Speed ×{}', [r.speed.toStringAsFixed(r.speed % 1 == 0 ? 0 : 1)])}',
              style: theme.textTheme.bodySmall,
            ),
            if (r.notice != null) Text(r.notice!, style: TextStyle(color: warnColor(context))),
          ],
        ),
      ),
    );
  }
}

class _CamerasCard extends StatelessWidget {
  const _CamerasCard({required this.cameras});
  final List<CameraInfo> cameras;

  int get synthetic => cameras.where((c) => !c.live && !c.label.startsWith('RECORDED')).length;

  @override
  Widget build(BuildContext context) => Card(
    margin: EdgeInsets.zero,
    child: ListTile(
      leading: const Icon(Icons.videocam_outlined),
      title: Text(context.t('Cameras')),
      subtitle: Text(
        [
          context.t('{} cameras, {} online', [
            cameras.length,
            cameras.where((c) => c.online).length,
          ]),
          if (synthetic > 0) '${context.t('SYNTHETIC')}: $synthetic',
        ].join(' · '),
      ),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => Navigator.of(
        context,
      ).push(MaterialPageRoute<void>(builder: (_) => const CamerasScreen())),
    ),
  );
}

class _IntersectionCard extends StatelessWidget {
  const _IntersectionCard({required this.view});
  final IntersectionView view;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final theme = Theme.of(context);
    final arms = view.sortedApproaches;
    final delay = s.sim?.lights[view.id];
    final maxQ = arms.fold<double>(60, (a, k) {
      final q = view.approaches[k]!.queueLengthM;
      return q > a ? q : a;
    });
    final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => Navigator.of(
          context,
        ).push(MaterialPageRoute<void>(builder: (_) => IntersectionScreen(iid: view.id))),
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
              Text(
                context.t('Total queue {} m', [view.totalQueueM.toStringAsFixed(0)]),
                style: theme.textTheme.bodySmall,
              ),
              if (delay != null)
                Text(
                  context.t('Delay {} s per vehicle, level {}', [
                    delay.delayS.toStringAsFixed(0),
                    delay.los,
                  ]),
                  style: theme.textTheme.bodySmall,
                ),
              const SizedBox(height: 8),
              for (final a in arms)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 2),
                  child: Row(
                    children: [
                      SizedBox(
                        width: 34 * scale,
                        child: Text(a, style: theme.textTheme.labelMedium),
                      ),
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
                        width: 56 * scale,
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
