import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app_state.dart';
import 'i18n.dart';
import 'twin.dart';

/// Colours that stay readable as text on both backgrounds (at least 4.5:1).
Color _tone(BuildContext c, int light, int dark) =>
    Color(Theme.of(c).brightness == Brightness.dark ? dark : light);

Color okColor(BuildContext c) => _tone(c, 0xFF1B7A42, 0xFF6FD79A);
Color warnColor(BuildContext c) => _tone(c, 0xFF8A5A00, 0xFFF0BE4B);
Color badColor(BuildContext c) => _tone(c, 0xFFB3261E, 0xFFFF8A80);

Color statusColor(BuildContext c, String status) => switch (status) {
  'online' => okColor(c),
  'stale' => warnColor(c),
  _ => badColor(c),
};

Color severityColor(BuildContext c, String severity) => switch (severity) {
  'critical' || 'error' => badColor(c),
  'warning' => warnColor(c),
  _ => Theme.of(c).colorScheme.primary,
};

/// Queue length (m) -> fill colour, same idea as the dashboard map: green, amber, red.
Color queueColor(double metres) {
  if (metres < 60) return const Color(0xFF2E9E5B);
  if (metres < 160) return const Color(0xFFC98A00);
  return const Color(0xFFD64545);
}

class Tag extends StatelessWidget {
  const Tag(this.text, {super.key, required this.color, this.icon});
  final String text;
  final Color color;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.14),
      borderRadius: BorderRadius.circular(10),
    ),
    child: Text.rich(
      TextSpan(
        children: [
          if (icon != null)
            WidgetSpan(
              alignment: PlaceholderAlignment.middle,
              child: Padding(
                padding: const EdgeInsets.only(right: 4),
                child: Icon(icon, size: 13, color: color),
              ),
            ),
          TextSpan(text: text),
        ],
      ),
      style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w700),
    ),
  );
}

class StatusChip extends StatelessWidget {
  const StatusChip(this.status, {super.key});
  final String status;

  @override
  Widget build(BuildContext context) => Tag(context.t(status), color: statusColor(context, status));
}

/// Says on every screen where the numbers come from, and whether they are still arriving.
class ProvenanceBar extends StatelessWidget {
  const ProvenanceBar({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final scheme = Theme.of(context).colorScheme;
    final (label, text, color) = switch (s.provenance) {
      Provenance.simulation => (
        'SIMULATION',
        'Digital twin (SUMO), not street data',
        scheme.primary,
      ),
      Provenance.simulationStale => (
        'SIMULATION',
        'The simulation is not reporting: last known values',
        warnColor(context),
      ),
      Provenance.synthetic => (
        'SYNTHETIC',
        'Generated test data, not street data',
        warnColor(context),
      ),
      Provenance.waiting => ('SIMULATION', 'Waiting for the first data', scheme.outline),
    };
    final liveCameras = s.cameras.where((c) => c.live && c.online).length;
    return Material(
      color: scheme.surfaceContainerHighest,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Tag(context.t(label), color: color),
                if (liveCameras > 0)
                  Tag('${context.t('LIVE CAMERA')} $liveCameras', color: okColor(context)),
                Text(context.t(text), style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
            if (!s.connected)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  s.lastMessage == null
                      ? context.t('Offline. Reconnecting…')
                      : context.t('Offline. Reconnecting… Last data {}', [clock(s.lastMessage!)]),
                  key: const Key('offline'),
                  style: TextStyle(color: badColor(context), fontWeight: FontWeight.w700),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class KpiTile extends StatelessWidget {
  const KpiTile({super.key, required this.label, required this.value, this.hint, this.color});

  final String label;
  final String value;
  final String? hint;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(label, style: t.textTheme.labelMedium),
            const SizedBox(height: 4),
            Text(
              value,
              style: t.textTheme.headlineSmall?.copyWith(color: color, fontWeight: FontWeight.w700),
            ),
            if (hint != null) Text(hint!, style: t.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

/// Tiles in rows. The content decides the height, so no text size can overflow a tile; large
/// text or a narrow screen gets one column.
class KpiGrid extends StatelessWidget {
  const KpiGrid({super.key, required this.tiles});
  final List<Widget> tiles;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
      final columns = (box.maxWidth / (150 * scale)).floor().clamp(1, 4);
      return Column(
        children: [
          for (var i = 0; i < tiles.length; i += columns)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: IntrinsicHeight(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (var k = i; k < i + columns; k++) ...[
                      if (k > i) const SizedBox(width: 8),
                      Expanded(child: k < tiles.length ? tiles[k] : const SizedBox()),
                    ],
                  ],
                ),
              ),
            ),
        ],
      );
    },
  );
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key});
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 16, bottom: 6),
    child: Text(text, style: Theme.of(context).textTheme.titleMedium),
  );
}

class InfoCard extends StatelessWidget {
  const InfoCard(this.text, {super.key});
  final String text;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.symmetric(vertical: 4),
    child: Padding(padding: const EdgeInsets.all(14), child: Text(text)),
  );
}

String clock(DateTime t) {
  final l = t.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(l.hour)}:${two(l.minute)}:${two(l.second)}';
}

/// "1 234": a thin space between thousands reads the same in Turkish and English.
String count(num v) =>
    v.round().toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+$)'), (_) => '\u2009');
