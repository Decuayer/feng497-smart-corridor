import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api_client.dart';
import '../app_state.dart';
import '../i18n.dart';
import '../models.dart';
import '../widgets.dart';

/// The backend's four example links in words; the ids come from its demo table.
const _linkNames = {
  'alsancak_konak_main': 'Alsancak – Konak, main road',
  'alsancak_alt_a': 'Alsancak – alternative road',
  'alt_a_to_konak': 'Alternative road – Konak',
  'cankaya_link': 'Çankaya connection',
};

String _linkName(BuildContext context, String id) =>
    _linkNames[id] == null ? prettyId(id) : context.t(_linkNames[id]!);

/// BPR route balancing (POST /route/recommend) on the backend's small EXAMPLE network, as on the
/// web. The backend needs the operator role for it.
class RoutesScreen extends StatefulWidget {
  const RoutesScreen({super.key});

  @override
  State<RoutesScreen> createState() => _RoutesScreenState();
}

class _RoutesScreenState extends State<RoutesScreen> {
  // ASSUMPTION: the same two example routes as the web dashboard's BPR panel.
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
      final r = await s.api.recommend({
        'Route A': _a.toList(),
        'Route B': _b.toList(),
      }, demandVph: _demand);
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
          Align(
            alignment: Alignment.centerLeft,
            child: Tag(context.t('EXAMPLE NETWORK'), color: warnColor(context)),
          ),
          const SizedBox(height: 4),
          Text(
            context.t(
              'Four example roads with assumed volumes. Not measured, not the digital twin.',
            ),
          ),
          SectionTitle(context.t('Roads')),
          Text(
            context.t('Travel time grows with the volume (BPR formula).'),
            style: theme.textTheme.bodySmall,
          ),
          const SizedBox(height: 6),
          Card(
            margin: EdgeInsets.zero,
            child: Column(
              children: [
                for (final l in s.links)
                  ListTile(
                    dense: true,
                    title: Text(_linkName(context, l.id)),
                    subtitle: Text(
                      context.t('{} of {} vehicles/h ({} % full)', [
                        count(l.volumeVph),
                        count(l.capacityVph),
                        l.fullPct.toStringAsFixed(0),
                      ]),
                    ),
                    trailing: Text('${l.travelTimeS.toStringAsFixed(0)} s'),
                  ),
                if (s.links.isEmpty) ListTile(title: Text(context.t('No links.'))),
              ],
            ),
          ),
          SectionTitle(context.t('Compare two routes')),
          _linkPicker(context.t('Route A'), _a, s.links),
          _linkPicker(context.t('Route B'), _b, s.links),
          const SizedBox(height: 8),
          Text(context.t('Demand: {} vehicles/h', [count(_demand)])),
          Slider(
            min: 200,
            max: 3000,
            divisions: 28,
            value: _demand,
            onChanged: (v) => setState(() => _demand = v),
          ),
          FilledButton(onPressed: ready ? _run : null, child: Text(context.t('Recommend a split'))),
          if (!operator)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                context.t('Your role is viewer. The operator role is needed to run this.'),
              ),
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
                  label: Text(_linkName(context, l.id)),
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
      Text(context.t('Result'), style: theme.textTheme.titleMedium),
      for (var i = 0; i < r.ranked.length; i++)
        Card(
          child: ListTile(
            title: Text(context.t(r.ranked[i].routeId)),
            subtitle: Text(
              context.t('fullest road {} %', [(100 * r.ranked[i].maxVcRatio).toStringAsFixed(0)]),
            ),
            trailing: Text('${r.ranked[i].travelTimeS.toStringAsFixed(0)} s'),
            leading: i == 0 ? const Icon(Icons.bolt, color: Color(0xFF2E9E5B)) : null,
          ),
        ),
      if (r.balancedSplitVph.isNotEmpty) ...[
        const SizedBox(height: 8),
        Text(
          context.t('Balanced split of {} vehicles/h', [count(total)]),
          style: theme.textTheme.titleSmall,
        ),
        for (final e in r.balancedSplitVph.entries)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                Expanded(child: Text(context.t(e.key))),
                Expanded(
                  flex: 2,
                  child: LinearProgressIndicator(
                    minHeight: 10,
                    value: total == 0 ? 0 : e.value / total,
                  ),
                ),
                Expanded(child: Text(count(e.value), textAlign: TextAlign.right)),
              ],
            ),
          ),
      ],
    ];
  }
}
