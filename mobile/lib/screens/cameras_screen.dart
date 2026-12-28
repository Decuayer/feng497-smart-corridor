import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../i18n.dart';
import '../twin.dart';
import '../widgets.dart';

/// Every registered camera with its origin (live, recorded, synthetic) and state. Observation
/// only (ADR 0006); the backend sends no pictures, only numbers.
class CamerasScreen extends StatelessWidget {
  const CamerasScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    int rank(CameraInfo c) => c.live
        ? 0
        : c.label.startsWith('RECORDED')
        ? 1
        : 2;
    final cameras = [...s.cameras]
      ..sort((a, b) => rank(a) != rank(b) ? rank(a) - rank(b) : a.name.compareTo(b.name));
    return Scaffold(
      appBar: AppBar(title: Text(context.t('Cameras'))),
      body: Column(
        children: [
          const ProvenanceBar(),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(12),
              children: [
                InfoCard(
                  context.t(
                    'Camera numbers are for observation only. They never control a signal.',
                  ),
                ),
                for (final c in cameras) _CameraRow(c: c),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CameraRow extends StatelessWidget {
  const _CameraRow({required this.c});
  final CameraInfo c;

  @override
  Widget build(BuildContext context) {
    final label = c.live
        ? 'LIVE CAMERA'
        : c.label.startsWith('RECORDED')
        ? 'RECORDED'
        : c.label.isEmpty
        ? 'NO DATA'
        : 'SYNTHETIC';
    final status = c.offlineAtSource && c.vehicles == null
        ? 'offline at the source'
        : c.online
        ? 'online'
        : c.state == 'STALE'
        ? 'stale'
        : 'offline';
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      title: Text(c.name),
      subtitle: Text(
        [
          c.vehicles == null
              ? context.t('no picture analysed yet')
              : context.t('{} vehicles in the picture', [c.vehicles]),
          if (c.lastSeen != null) clock(c.lastSeen!),
        ].join(' · '),
      ),
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Tag(
            context.t(label),
            color: label == 'SYNTHETIC' || label == 'NO DATA'
                ? warnColor(context)
                : okColor(context),
          ),
          const SizedBox(height: 2),
          Text(
            context.t(status),
            style: TextStyle(fontSize: 11, color: statusColor(context, status)),
          ),
        ],
      ),
    );
  }
}
