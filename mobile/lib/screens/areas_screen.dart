import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';

import '../api_client.dart';
import '../app_state.dart';
import '../i18n.dart';
import '../models.dart';
import '../twin.dart';
import '../widgets.dart';

const _strategyNames = {
  'b0': 'Fixed plans',
  'b1': 'Re-timed fixed plans',
  's1_acyclic': 'S1 max-pressure',
  's1_fair': 'S1-fair',
};

/// The further pilot areas: choose one, see its lights and what the strategies did in the
/// simulation. Nothing here is live and nothing can be switched.
class AreasScreen extends StatefulWidget {
  const AreasScreen({super.key});

  @override
  State<AreasScreen> createState() => _AreasScreenState();
}

class _AreasScreenState extends State<AreasScreen> {
  late Future<List<PilotArea>> _areas;
  int _index = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() => _areas = context.read<AppState>().api.areas();

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(context.t('Pilot areas'))),
    body: FutureBuilder(
      future: _areas,
      builder: (context, snap) {
        if (snap.hasError) {
          final e = snap.error;
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(e is ApiException ? e.message : '$e'),
                TextButton(onPressed: () => setState(_load), child: Text(context.t('Try again'))),
              ],
            ),
          );
        }
        final areas = snap.data;
        if (areas == null) return const Center(child: CircularProgressIndicator());
        if (areas.isEmpty) return Center(child: Text(context.t('No further pilot area.')));
        return _body(context, areas);
      },
    ),
  );

  Widget _body(BuildContext context, List<PilotArea> areas) {
    final area = areas[_index];
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        DropdownButtonFormField<int>(
          key: const Key('area'),
          initialValue: _index,
          isExpanded: true,
          decoration: InputDecoration(labelText: context.t('Pilot area')),
          items: [
            for (final (i, a) in areas.indexed)
              DropdownMenuItem(
                value: i,
                child: Text(a.name, overflow: TextOverflow.ellipsis),
              ),
          ],
          onChanged: (i) => setState(() => _index = i ?? 0),
        ),
        const SizedBox(height: 10),
        Text(
          context.t('RECORDED SIMULATION'),
          style: Theme.of(context).textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
        ),
        InfoCard(
          context.t(
            area.counted
                ? 'Not live. One street of this area is counted, the other traffic is assumed: the numbers show how the strategies behave here, not a benefit for İzmir. The fixed plans were computed for exactly this traffic, which favours them.'
                : 'Not live. The traffic of this area is assumed, no count exists: the numbers show how the strategies behave here, not a benefit for İzmir. The fixed plans were computed for exactly this traffic, which favours them.',
          ),
        ),
        SizedBox(height: 220, child: _AreaMap(key: ValueKey(area.id), area)),
        if (area.results.isEmpty) InfoCard(context.t('No results for this area yet.')),
        for (final e in area.results.entries) ...[
          SectionTitle(context.t(scenarioName(e.key))),
          Text(context.t('Total delay, mean of {} simulated days', [area.seeds])),
          for (final r in e.value) _ResultCard(r),
        ],
      ],
    );
  }
}

class _ResultCard extends StatelessWidget {
  const _ResultCard(this.r);
  final AreaResult r;

  @override
  Widget build(BuildContext context) {
    final change = r.changePct;
    final sign = (change ?? 0) > 0 ? '+' : '';
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              context.t(_strategyNames[r.strategy] ?? r.strategy),
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            Text(context.t('{} veh-h (±{})', [r.delayVehH.round(), r.ci.round()])),
            if (change != null)
              Text(
                r.clear
                    ? context.t('against the fixed plans: {} % (±{})', [
                        '$sign${change.toStringAsFixed(1)}',
                        r.changeCi!.toStringAsFixed(1),
                      ])
                    : context.t('no clear difference from the fixed plans'),
              ),
            if (r.sideStreetS != null)
              Text(context.t('slowest side streets: {} s', [r.sideStreetS!.round()])),
          ],
        ),
      ),
    );
  }
}

class _AreaMap extends StatelessWidget {
  const _AreaMap(this.area, {super.key});
  final PilotArea area;

  @override
  Widget build(BuildContext context) {
    final points = [for (final l in area.lights) LatLng(l.lat, l.lon)];
    return FlutterMap(
      options: MapOptions(
        initialCameraFit: CameraFit.coordinates(
          coordinates: points,
          padding: const EdgeInsets.all(48),
          maxZoom: 16,
        ),
      ),
      children: [
        TileLayer(
          urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          userAgentPackageName: 'tr.edu.izmir.corridor.smartcorridor',
          // no internet: the lights stay on a plain map
          tileProvider: NetworkTileProvider(silenceExceptions: true),
        ),
        MarkerLayer(
          markers: [
            for (final l in area.lights)
              Marker(
                point: LatLng(l.lat, l.lon),
                width: 30,
                height: 30,
                child: Tooltip(
                  message: l.name,
                  child: const Icon(Icons.traffic, color: Color(0xFF1F6FEB), size: 28),
                ),
              ),
          ],
        ),
        const Align(
          alignment: Alignment.bottomRight,
          child: Text(
            '© OpenStreetMap contributors',
            style: TextStyle(
              fontSize: 10,
              backgroundColor: Color(0xB3FFFFFF),
              color: Colors.black87,
            ),
          ),
        ),
      ],
    );
  }
}
