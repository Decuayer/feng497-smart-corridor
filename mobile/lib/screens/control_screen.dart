import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api_client.dart';
import '../app_state.dart';
import '../i18n.dart';
import '../twin.dart';
import '../widgets.dart';

/// Green wave with ETA per light, and for operators and admins: ambulance and strategy. Commands
/// go through the backend's audited `POST /ai/control` and act on the SIMULATION only (ADR 0009).
class ControlScreen extends StatefulWidget {
  const ControlScreen({super.key});

  @override
  State<ControlScreen> createState() => _ControlScreenState();
}

class _ControlScreenState extends State<ControlScreen> {
  String _route = ambulanceRoutes.keys.first;
  bool _busy = false;

  Future<bool> _confirm(String title, String text, String action) async =>
      await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(title),
          content: Text(text),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(ctx.tr('Cancel'))),
            FilledButton(
              key: const Key('confirm'),
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(action),
            ),
          ],
        ),
      ) ??
      false;

  Future<void> _send(Map<String, Object> body) async {
    final messenger = ScaffoldMessenger.of(context);
    final state = context.read<AppState>();
    void say(String text) => messenger
      ..clearSnackBars()
      ..showSnackBar(SnackBar(content: Text(text)));
    setState(() => _busy = true);
    say(context.tr('Sent, waiting for the simulation…'));
    String result;
    try {
      final answer = await state.command(body);
      if (!mounted) return;
      result = switch (answer?.result) {
        'applied' => context.tr('Applied by the simulation.'),
        'pending' => context.tr('Accepted: it takes effect at the next phase end.'),
        null => context.tr('The simulation is not running.'),
        _ => context.tr('Refused: {}', [answer!.reason]),
      };
    } on ApiException catch (e) {
      if (!mounted) return;
      result = context.tr('Refused: {}', [e.message]);
    }
    say(result);
    setState(() => _busy = false);
  }

  Future<void> _ambulance() async {
    final ok = await _confirm(
      context.tr('Send a simulated ambulance?'),
      context.tr('It drives {} and asks the lights for a green wave.', [
        context.tr(ambulanceRoutes[_route]!),
      ]),
      context.tr('Send'),
    );
    if (ok) {
      await _send({
        'command': 'dispatch_emergency',
        'vehicle_type': 'ambulance',
        'route_id': _route,
      });
    }
  }

  Future<void> _strategy(String id) async {
    final ok = await _confirm(
      context.tr('Switch strategy?'),
      context.tr(
        '{} will control all lights of the simulation. Each light changes at its next phase end.',
        [context.tr(controllerNames[id]!)],
      ),
      context.tr('Switch'),
    );
    if (ok) {
      await _send({'command': 'set_controller', 'controller': id, 'guard': false, 'gate': false});
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final running = s.runtime?.online ?? false;
    final operator = s.session?.isOperator ?? false;
    final may = operator && running && s.connected && !_busy;
    final waves = s.preclears;
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        InfoCard(context.t('These controls change the simulation, never a real traffic light.')),
        if (!operator)
          InfoCard(context.t('Your role may only watch. An operator or admin can send commands.')),
        if (!running) InfoCard(context.t('The simulation is not running.')),
        SectionTitle(context.t('Green wave')),
        if (waves.isEmpty) InfoCard(context.t('No light is being pre-cleared.')),
        for (final w in waves)
          Card(
            margin: const EdgeInsets.symmetric(vertical: 4),
            child: ListTile(
              leading: Icon(Icons.traffic, color: okColor(context)),
              title: Text(s.lightName(w.intersectionId)),
              trailing: Text(
                w.etaS == null
                    ? context.t('arriving now')
                    : context.t('arriving in {} s', [w.etaS]),
                style: TextStyle(color: okColor(context), fontWeight: FontWeight.w700),
              ),
            ),
          ),
        for (final e in s.emergencies)
          if (e.next.isNotEmpty)
            InfoCard(
              '${e.vehicleId}\n${context.t('Next: {}', [e.next.map(s.lightName).join(' → ')])}',
            ),
        if (operator) ...[
          SectionTitle(context.t('Send ambulance')),
          Card(
            margin: EdgeInsets.zero,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DropdownButtonFormField<String>(
                    initialValue: _route,
                    isExpanded: true,
                    decoration: InputDecoration(
                      labelText: context.t('Route'),
                      border: const OutlineInputBorder(),
                    ),
                    items: [
                      for (final r in ambulanceRoutes.entries)
                        DropdownMenuItem(value: r.key, child: Text(context.t(r.value))),
                    ],
                    onChanged: (v) => setState(() => _route = v!),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    key: const Key('ambulance'),
                    onPressed: may ? _ambulance : null,
                    icon: const Icon(Icons.local_hospital),
                    label: Text(context.t('Send ambulance')),
                  ),
                ],
              ),
            ),
          ),
        ],
        SectionTitle(context.t('Strategy')),
        for (final c in controllerNames.entries)
          Card(
            margin: const EdgeInsets.symmetric(vertical: 3),
            child: ListTile(
              key: Key('strategy-${c.key}'),
              title: Text(context.t(c.value)),
              selected: s.runtime?.controller == c.key,
              trailing: s.runtime?.controller == c.key
                  ? Tag(context.t('active'), color: okColor(context))
                  : s.runtime?.pending == c.key
                  ? Tag(context.t('changing…'), color: warnColor(context))
                  : null,
              onTap: may && s.runtime?.controller != c.key ? () => _strategy(c.key) : null,
            ),
          ),
      ],
    );
  }
}
