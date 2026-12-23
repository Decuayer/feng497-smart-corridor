import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api_client.dart';
import '../app_state.dart';
import '../models.dart';

/// BPR route balancing (POST /route/recommend). The backend needs the operator role for it.
class RoutesScreen extends StatefulWidget {
  const RoutesScreen({super.key});

  @override
  State<RoutesScreen> createState() => _RoutesScreenState();
}

class _RoutesScreenState extends State<RoutesScreen> {
  // ASSUMPTION: same two example routes as the web dashboard's BPR panel; the real network
  // comes from the analysis/ and simulation/ modules.
  final Set<String> _a = {'alsancak_konak_main'};
  final Set<String> _b = {'alsancak_alt_a', 'alt_a_to_konak'};
  double _demand = 1200;
  RouteResult? _result;
  String? _error;
  bool _busy = false;

  Future<void> _run() async {
    final s = context.read<AppState>();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await s.api.recommend(
        {'route A': _a.toList(), 'route B': _b.toList()},
        demandVph: _demand,
      );
      if (mounted) setState(() => _result = r);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final theme = Theme.of(context);
    final operator = s.session?.isOperator ?? false;
    final ready = _a.isNotEmpty && _b.isNotEmpty && operator && !_busy;
    return RefreshIndicator(
      onRefresh: s.loadAll,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Text('Link table (BPR)', style: theme.textTheme.titleMedium),
          const SizedBox(height: 6),
          Card(
            child: Column(
              children: [
                for (final l in s.links)
                  ListTile(
                    dense: true,
                    title: Text(l.id),
                    subtitle: Text(
                      'v/c ${(l.volumeVph / l.capacityVph).toStringAsFixed(2)} · ${l.volumeVph.toStringAsFixed(0)}/${l.capacityVph.toStringAsFixed(0)} veh/h',
                    ),
                    trailing: Text('${l.travelTimeS.toStringAsFixed(0)} s'),
                  ),
                if (s.links.isEmpty) const ListTile(title: Text('No links.')),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Text('Compare two routes', style: theme.textTheme.titleMedium),
          _linkPicker('Route A', _a, s.links),
          _linkPicker('Route B', _b, s.links),
          const SizedBox(height: 8),
          Text('Demand: ${_demand.toStringAsFixed(0)} veh/h'),
          Slider(
            min: 200,
            max: 3000,
            divisions: 28,
            value: _demand,
            onChanged: (v) => setState(() => _demand = v),
          ),
          FilledButton(onPressed: ready ? _run : null, child: const Text('Recommend')),
          if (!operator)
            const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text('Your role is viewer. The operator role is needed to run this.'),
            ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
            ),
          if (_result != null) ..._resultViews(theme, _result!),
        ],
      ),
    );
  }

  Widget _linkPicker(String title, Set<String> chosen, List<Link> links) {
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.labelLarge),
          Wrap(
            spacing: 6,
            children: [
              for (final l in links)
                FilterChip(
                  label: Text(l.id),
                  selected: chosen.contains(l.id),
                  onSelected: (v) => setState(() => v ? chosen.add(l.id) : chosen.remove(l.id)),
                ),
            ],
          ),
        ],
      ),
    );
  }

  List<Widget> _resultViews(ThemeData theme, RouteResult r) {
    final total = r.balancedSplitVph.values.fold<double>(0, (a, b) => a + b);
    return [
      const SizedBox(height: 16),
      Text('Result', style: theme.textTheme.titleMedium),
      for (var i = 0; i < r.ranked.length; i++)
        Card(
          child: ListTile(
            title: Text(r.ranked[i].routeId),
            subtitle: Text('max v/c ${r.ranked[i].maxVcRatio.toStringAsFixed(2)}'),
            trailing: Text('${r.ranked[i].travelTimeS.toStringAsFixed(0)} s'),
            leading: i == 0 ? const Icon(Icons.bolt, color: Color(0xFF2E9E5B)) : null,
          ),
        ),
      if (r.balancedSplitVph.isNotEmpty) ...[
        const SizedBox(height: 8),
        Text('Balanced split of ${total.toStringAsFixed(0)} veh/h', style: theme.textTheme.titleSmall),
        for (final e in r.balancedSplitVph.entries)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                SizedBox(width: 70, child: Text(e.key)),
                Expanded(child: LinearProgressIndicator(minHeight: 10, value: total == 0 ? 0 : e.value / total)),
                SizedBox(width: 64, child: Text('${e.value.toStringAsFixed(0)}', textAlign: TextAlign.right)),
              ],
            ),
          ),
      ],
    ];
  }
}
