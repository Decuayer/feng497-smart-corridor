import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../models.dart';
import '../widgets.dart';

/// One intersection: live queue / occupancy chart per approach, current numbers, signal state.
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
      return Scaffold(appBar: AppBar(title: Text(s.lightName(widget.iid))), body: const Center(child: Text('No data yet')));
    }
    final arms = view.sortedApproaches;
    if (_approach == null && arms.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _approach == null) _select(arms.first);
      });
    }
    final points = s.history['${widget.iid}|$_approach'] ?? const <HistoryPoint>[];
    final spots = <FlSpot>[
      for (var i = 0; i < points.length; i++)
        FlSpot(i.toDouble(), _occupancy ? points[i].occupancyPct : points[i].queueLengthM),
    ];
    final signal = s.signals[widget.iid];
    final reading = _approach == null ? null : view.approaches[_approach];
    final controller = signal?['controller'];

    return Scaffold(
      appBar: AppBar(title: Text(s.lightName(widget.iid)), actions: [Padding(padding: const EdgeInsets.only(right: 12), child: StatusChip(view.status))]),
      body: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Wrap(
            spacing: 8,
            children: [
              for (final a in arms)
                ChoiceChip(label: Text(a), selected: a == _approach, onSelected: (_) => _select(a)),
            ],
          ),
          const SizedBox(height: 8),
          SegmentedButton<bool>(
            segments: const [
              ButtonSegment(value: false, label: Text('Queue (m)')),
              ButtonSegment(value: true, label: Text('Occupancy (%)')),
            ],
            selected: {_occupancy},
            onSelectionChanged: (v) => setState(() => _occupancy = v.first),
          ),
          const SizedBox(height: 12),
          SizedBox(
            height: 220,
            child: spots.length < 2
                ? Center(child: Text(_error ?? 'Collecting data...'))
                : LineChart(
                    LineChartData(
                      minY: 0,
                      gridData: FlGridData(drawVerticalLine: false),
                      borderData: FlBorderData(show: false),
                      titlesData: FlTitlesData(
                        topTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                      ),
                      lineBarsData: [
                        LineChartBarData(
                          spots: spots,
                          isCurved: true,
                          barWidth: 2.5,
                          color: theme.colorScheme.primary,
                          dotData: FlDotData(show: false),
                          belowBarData: BarAreaData(
                            show: true,
                            color: theme.colorScheme.primary.withValues(alpha: 0.12),
                          ),
                        ),
                      ],
                    ),
                  ),
          ),
          const SizedBox(height: 8),
          if (reading != null)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Approach $_approach, ${clock(reading.ts)}', style: theme.textTheme.titleSmall),
                    const SizedBox(height: 6),
                    Text('Queue length: ${reading.queueLengthM.toStringAsFixed(1)} m'),
                    Text('Occupancy: ${reading.occupancyPct.toStringAsFixed(1)} %'),
                    Text('Vehicles: ${reading.counts.entries.where((e) => e.value > 0).map((e) => '${e.key} ${e.value}').join(', ')}'),
                    if (reading.inferenceMs != null) Text('Edge inference: ${reading.inferenceMs!.toStringAsFixed(0)} ms'),
                  ],
                ),
              ),
            ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Signal', style: theme.textTheme.titleSmall),
                  const SizedBox(height: 6),
                  if (signal == null)
                    const Text('No signal data for this light yet.')
                  else ...[
                    if (signal['requested_phase'] != null)
                      Text('Requested phase: ${signal['requested_phase']} (${signal['command_mode'] ?? '-'})'),
                    if (controller is Map) ...[
                      Text('Controller mode: ${controller['mode']}'),
                      if (controller['phase_id'] != null) Text('Phase: ${controller['phase_id']}'),
                      if (controller['stage'] != null) Text('Stage: ${controller['stage']}'),
                    ],
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
