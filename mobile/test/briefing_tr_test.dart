import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/briefing_tr.dart';

void main() {
  test('the sentences of the running demo are given in Turkish', () {
    const sentences = [
      'Log 12:42-13:12 on 2026-12-24: accidents 0, lane closures 0, emergency vehicles 7, '
          'congestion episodes 2, sensor faults 0, forecast alerts 0 [F1].',
      'Emergency vehicle ambulance-sim-01: priority request at 12:45; signal preemption at 2 '
          'intersections (Konak Pier, Çankaya); last release at 12:47. Queues recovered within 61 s '
          'after release. [F2]',
      'Fallback at 12:56: lights (Alsancak Station, Lozan) ran their local Webster plan instead of '
          'the active strategy. [F6]',
      'Other: Incident injected on 732268593#1 (simulation): lane 1 blocked for 180 s. [F14]',
    ];
    final english = RegExp(r'\b(the|at|on|of|with|after|lane|from)\b');
    for (final s in sentences) {
      final tr = briefingText(s, turkish: true);
      expect(tr, isNot(contains(english)), reason: tr);
      expect(tr, contains(RegExp(r'\[F\d+\]')), reason: 'the source of the fact stays');
      expect(briefingText(s, turkish: false), s);
    }
  });

  test('the event log of the running demo is given in Turkish', () {
    const lines = {
      'P3 requested by fixed_time (sim_only)': 'P3 istendi: sabit planlar (yalnız simülasyon)',
      'admin sent dispatch_emergency to the AI':
          'admin yapay zekâya gönderdi: acil durum aracı gönderme',
      'Controller switched from optimised_fixed to fixed_time.':
          'Strateji değişti: yeniden ayarlanmış planlar → sabit planlar.',
      'Lane 1 of Şair Eşref Bulvarı is blocked.': 'Şair Eşref Bulvarı: 1. şerit kapalı.',
      'Emergency trip of ambulance-sim-1 ended': 'ambulance-sim-1 yolculuğu bitti',
    };
    lines.forEach((en, tr) {
      expect(eventText(en, turkish: true), tr);
      expect(eventText(en, turkish: false), en);
    });
  });

  test('an unknown sentence stays as it is', () {
    expect(briefingText('Something new happened.', turkish: true), 'Something new happened.');
  });
}
