/// The operator briefing is written in English by the backend, from fixed sentences
/// (ai/src/corridor_ai/decision_support/facts.py). This gives them in Turkish; a sentence that is
/// not known, for example one written by a language model, stays as it is.
library;

final _sentences = <(RegExp, String)>[
  (
    RegExp(
      r'Log (\S+) on (\S+): accidents (\d+), lane closures (\d+), emergency vehicles (\d+), '
      r'congestion episodes (\d+), sensor faults (\d+), forecast alerts (\d+)',
    ),
    'Günlük {1}, {2}: kaza {3}, şerit kapanması {4}, acil durum aracı {5}, sıkışıklık {6}, '
        'algılayıcı arızası {7}, tahmin uyarısı {8}',
  ),
  (
    RegExp(
      r'Emergency vehicle (\S+): priority request at (\S+); signal preemption at (\d+) '
      r'intersections \(([^)]*)\); last release at ([\d:]+)\.',
    ),
    'Acil durum aracı {1}: öncelik isteği {2}; {3} kavşakta sinyal önceliği ({4}); '
        'son bırakma {5}.',
  ),
  (
    RegExp(r'Queues recovered within (\d+) s after release\.'),
    'Kuyruklar bırakmadan sonra {1} s içinde normale döndü.',
  ),
  (
    RegExp(
      r'Fallback at (\S+): lights \(([^)]*)\) ran their local Webster plan instead of the active strategy\.',
    ),
    'Yedek kip {1}: ({2}) ışıkları etkin strateji yerine yerel Webster planıyla çalıştı.',
  ),
  (
    RegExp(
      r'(?:Other: )?Incident injected on (\S+) \(simulation\): lane (\d+) blocked for (\d+) s\.?',
    ),
    '{1} üzerinde kaza (simülasyon): {2}. şerit {3} s kapalı.',
  ),
  (
    RegExp(
      r'Queue above threshold on the (\S+) approach of (.+?) from (\S+) until (\S+) \((\d+) min\); '
      r'peak (\d+) halting vehicles\.',
    ),
    '{2}, {1} yaklaşımı: kuyruk {3}–{4} arasında ({5} dk) eşiğin üstünde; en çok {6} duran araç.',
  ),
  (
    RegExp(r'Sensor (\S+) at (.+?) offline since (\S+)\.'),
    '{2}, {1} algılayıcısı {3} saatinden beri kapalı.',
  ),
  (
    RegExp(
      r'Sensor (\S+) at (.+?) offline from (\S+) to (\S+) \(([\d.]+) min\); '
      r'queue data from it is missing\.',
    ),
    '{2}, {1} algılayıcısı {3}–{4} arasında kapalıydı ({5} dk); kuyruk verisi eksik.',
  ),
];

/// [text] with every known sentence in Turkish, or unchanged when [turkish] is false.
String briefingText(String text, {required bool turkish}) {
  if (!turkish) return text;
  var out = text;
  for (final (pattern, sentence) in _sentences) {
    out = out.replaceAllMapped(
      pattern,
      (m) => sentence.replaceAllMapped(
        RegExp(r'\{(\d)\}'),
        (g) => m.group(int.parse(g.group(1)!)) ?? '',
      ),
    );
  }
  return out;
}
