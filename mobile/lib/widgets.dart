import 'package:flutter/material.dart';

Color statusColor(String status) => switch (status) {
      'online' => const Color(0xFF2E9E5B),
      'stale' => const Color(0xFFE0A100),
      _ => const Color(0xFFD64545),
    };

Color severityColor(String severity) => switch (severity) {
      'critical' || 'error' => const Color(0xFFD64545),
      'warning' => const Color(0xFFE0A100),
      _ => const Color(0xFF3B7DD8),
    };

/// Queue length (m) -> colour, same idea as the dashboard map: green, amber, red.
Color queueColor(double metres) {
  if (metres < 60) return const Color(0xFF2E9E5B);
  if (metres < 160) return const Color(0xFFE0A100);
  return const Color(0xFFD64545);
}

class StatusChip extends StatelessWidget {
  const StatusChip(this.status, {super.key});
  final String status;

  @override
  Widget build(BuildContext context) {
    final c = statusColor(status);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: c.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(status, style: TextStyle(color: c, fontSize: 12, fontWeight: FontWeight.w600)),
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

String clock(DateTime t) {
  final l = t.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(l.hour)}:${two(l.minute)}:${two(l.second)}';
}
