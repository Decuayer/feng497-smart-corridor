import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../i18n.dart';
import '../models.dart';
import '../twin.dart';
import '../widgets.dart';

/// One intersection: queue or occupancy over time per approach, current numbers, signal state.
class IntersectionScreen extends StatefulWidget {
  const IntersectionScreen({super.key, required this.iid});
  final String iid;

  @override
  State<IntersectionScreen> createState() => _IntersectionScreenState();
}

class _IntersectionScreenState extends State<IntersectionScreen> {
  String? _approach;
  bool _occupancy = false;
  String? _error;

  Future<void> _select(String approach) async {
    setState(() {
      _approach = approach;
      _error = null;
    });
    try {
      await context.read<AppState>().loadHistory(widget.iid, approach);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final view = s.views[widget.iid];
    final theme = Theme.of(context);
    if (view == null) {
      return Scaffold(
        appBar: AppBar(title: Text(s.lightName(widget.iid))),
        body: Column(
          children: [
            const ProvenanceBar(),
            Expanded(child: Center(child: Text(context.t('No data yet')))),
          ],
        ),
      );
    }
    final arms = view.sortedApproaches;
    if (_approach == null && arms.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _approach == null) _select(arms.first);
      });
    }
    final points = s.history['${widget.iid}|$_approach'] ?? const <HistoryPoint>[];
    final reading = _approach == null ? null : view.approaches[_approach];
    final seen = reading?.counts.entries
        .where((e) => e.value > 0)
        .map((e) => '${context.t(e.key)} ${e.value}')
        .join(', ');

    return Scaffold(
      appBar: AppBar(
        title: Text(s.lightName(widget.iid)),
        actions: [
          Padding(padding: const EdgeInsets.only(right: 12), child: StatusChip(view.status)),
        ],
      ),
      body: Column(
        children: [
          const ProvenanceBar(),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(12),
              children: [
                Wrap(
                  spacing: 8,
                  children: [
                    for (final a in arms)
                      ChoiceChip(
                        label: Text(a),
                        selected: a == _approach,
                        onSelected: (_) => _select(a),
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                SegmentedButton<bool>(
                  segments: [
                    ButtonSegment(value: false, label: Text(context.t('Queue (m)'))),
                    ButtonSegment(value: true, label: Text(context.t('Occupancy (%)'))),
                  ],
                  selected: {_occupancy},
                  onSelectionChanged: (v) => setState(() => _occupancy = v.first),
                ),
                const SizedBox(height: 12),
                if (points.length < 2)
                  SizedBox(
                    height: 200,
                    child: Center(child: Text(_error ?? context.t('Collecting data…'))),
                  )
                else
                  HistoryChart(points: points, occupancy: _occupancy),
                const SizedBox(height: 8),
                if (reading != null)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            context.t('Approach {}, {}', [_approach, clock(reading.ts)]),
                            style: theme.textTheme.titleSmall,
                          ),
                          const SizedBox(height: 6),
                          Text(
                            context.t('Queue length: {} m', [
                              reading.queueLengthM.toStringAsFixed(1),
                            ]),
                          ),
                          Text(
                            context.t('Occupancy: {} %', [reading.occupancyPct.toStringAsFixed(1)]),
                          ),
                          Text(
                            context.t('Vehicles: {}', [
                              seen == null || seen.isEmpty ? context.t('none') : seen,
                            ]),
                          ),
                        ],
                      ),
                    ),
                  ),
                _SignalCard(signal: s.signals[widget.iid]),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SignalCard extends StatelessWidget {
  const _SignalCard({required this.signal});
  final Map<String, dynamic>? signal;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final s = signal;
    final c = s?['controller'] as Map?;
    // The controller's own report wins over what was requested (as on the web).
    final phase = c?['phase_id'] ?? s?['requested_phase'];
    final stage = c?['stage'];
    final preempted = s?['command_mode'] == 'preemption';
    final issuer = s?['issuer'];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(context.t('Signal'), style: theme.textTheme.titleSmall),
            const SizedBox(height: 6),
            if (phase == null)
              Text(context.t('No signal data for this light yet.'))
            else ...[
              Wrap(
                spacing: 8,
                runSpacing: 4,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    context.t('Phase {}', [phase]),
                    style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  if (stage != null)
                    Tag(
                      context.t('$stage'),
                      color: switch (stage) {
                        'green' => okColor(context),
                        'yellow' => warnColor(context),
                        _ => badColor(context),
                      },
                    ),
                  if (preempted) Tag(context.t('preemption'), color: badColor(context)),
                ],
              ),
              if (issuer != null)
                Text(
                  context.t('Decided by: {}', [
                    context.t(issuerNames[issuer] ?? prettyId('$issuer')),
                  ]),
                ),
              if (c?['mode'] != null)
                Text(context.t('Controller: {}', [context.t('${c!['mode']}')])),
              if (c?['interlock_tripped'] == true)
                Text(
                  context.t('Interlock tripped'),
                  style: TextStyle(color: badColor(context), fontWeight: FontWeight.w700),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

/// A step that gives 3 to 6 round labels between 0 and [max].
double niceStep(double max) {
  if (max <= 0) return 1;
  final raw = max / 4;
  final p = math.pow(10, (math.log(raw) / math.ln10).floor()).toDouble();
  for (final m in [1, 2, 5, 10]) {
    if (m * p >= raw) return m * p;
  }
  return 10 * p;
}

/// Queue (m) or occupancy (%) over the clock time, with units on the axis and in the tooltip.
class HistoryChart extends StatelessWidget {
  const HistoryChart({super.key, required this.points, required this.occupancy});
  final List<HistoryPoint> points;
  final bool occupancy;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scale = MediaQuery.textScalerOf(context).scale(11) / 11;
    final style = theme.textTheme.labelSmall ?? const TextStyle(fontSize: 11);
    final unit = occupancy ? '%' : 'm';
    final t0 = points.first.ts;
    double x(HistoryPoint p) => p.ts.difference(t0).inMilliseconds / 1000;
    double y(HistoryPoint p) => occupancy ? p.occupancyPct : p.queueLengthM;
    final span = math.max(1.0, x(points.last));
    final top = points.map(y).fold<double>(0, math.max);
    final step = occupancy ? 25.0 : niceStep(math.max(top, 10));
    final maxY = occupancy ? 100.0 : (math.max(top, 10) / step).ceil() * step;
    final minutes = math.max(1, (span / 60).round());
    final hm = span < 300;
    String time(double v) {
      final c = clock(t0.add(Duration(milliseconds: (v * 1000).round())));
      return hm ? c : c.substring(0, 5);
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          context.t(
            occupancy
                ? 'Lane occupancy in percent, last {} min'
                : 'Queue length in metres, last {} min',
            [minutes],
          ),
          style: theme.textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        SizedBox(
          height: 220,
          child: LineChart(
            LineChartData(
              minX: 0,
              maxX: span,
              minY: 0,
              maxY: maxY,
              gridData: FlGridData(
                drawVerticalLine: false,
                horizontalInterval: step,
                getDrawingHorizontalLine: (_) =>
                    FlLine(color: theme.colorScheme.outlineVariant, strokeWidth: 1),
              ),
              borderData: FlBorderData(show: false),
              titlesData: FlTitlesData(
                topTitles: const AxisTitles(),
                rightTitles: const AxisTitles(),
                leftTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    interval: step,
                    reservedSize: 46 * scale,
                    getTitlesWidget: (v, meta) => SideTitleWidget(
                      axisSide: meta.axisSide,
                      child: Text('${v.toStringAsFixed(step < 1 ? 1 : 0)} $unit', style: style),
                    ),
                  ),
                ),
                bottomTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    interval: span / 2,
                    reservedSize: 26 * scale,
                    getTitlesWidget: (v, meta) => SideTitleWidget(
                      axisSide: meta.axisSide,
                      fitInside: SideTitleFitInsideData.fromTitleMeta(meta),
                      child: Text(time(v), style: style),
                    ),
                  ),
                ),
              ),
              lineTouchData: LineTouchData(
                touchTooltipData: LineTouchTooltipData(
                  fitInsideHorizontally: true,
                  fitInsideVertically: true,
                  getTooltipColor: (_) => theme.colorScheme.inverseSurface,
                  getTooltipItems: (spots) => [
                    for (final p in spots)
                      LineTooltipItem(
                        '${p.y.toStringAsFixed(1)} $unit\n${clock(t0.add(Duration(seconds: p.x.round())))}',
                        TextStyle(
                          color: theme.colorScheme.onInverseSurface,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                  ],
                ),
              ),
              lineBarsData: [
                LineChartBarData(
                  spots: [for (final p in points) FlSpot(x(p), y(p))],
                  barWidth: 2.5,
                  color: theme.colorScheme.primary,
                  dotData: const FlDotData(show: false),
                  belowBarData: BarAreaData(
                    show: true,
                    color: theme.colorScheme.primary.withValues(alpha: 0.12),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
