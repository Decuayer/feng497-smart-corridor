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

/// Lines of the event log. Their parts are names from [_names] or numbers.
final _events = <(RegExp, String)>[
  (
    RegExp(r'^Queue (?:of|/) (\d+) halting vehicles on the (\S+) approach \(threshold (\d+)\)\.$'),
    'Kuyruk: {2} yaklaşımında {1} duran araç (eşik {3}).',
  ),
  (RegExp(r'^(.*?) requested by (.*?) \((.*?)\)$'), '{1} istendi: {2} ({3})'),
  (
    RegExp(
      r'^Preemption ended \(passed\) after (.*?) s; control returned to the base controller\.$',
    ),
    'Yeşil dalga {1} s sonra bitti (araç geçti); kontrol ana stratejiye döndü.',
  ),
  (
    RegExp(
      r'^Queue back to pre\-preemption level \((.*?) vs (.*?) vehicles\) (.*?) s after release\.$',
    ),
    'Kuyruk, bırakmadan {3} s sonra yeşil dalgadan önceki düzeye indi ({1} / {2} araç).',
  ),
  (
    RegExp(
      r'^Pre\-clearing for (.*?) (.*?): ETA (.*?) s, (.*?) vehicles to clear on its approach \(lookahead rank (.*?)\)\.$',
    ),
    '{1} {2} için ışık önceden açılıyor: varış {3} s, önünde boşalacak {4} araç (sıradaki {5}. ışık).',
  ),
  (RegExp(r'^Emergency trip of (.*?) ended$'), '{1} yolculuğu bitti'),
  (RegExp(r'^(.*?) applied dispatch_emergency: (.*)$'), '{1} uyguladı: acil durum aracı gönderme'),
  (
    RegExp(r'^(.*?) applied inject_incident: (.*?), lane (.*?); clears by itself$'),
    '{1} uyguladı: {2}, {3}. şerit kapalı; kendiliğinden açılır',
  ),
  (RegExp(r'^(.*?) applied (.*)$'), '{1} uyguladı: {2}'),
  (RegExp(r'^(.*?) sent (.*?) to the AI$'), '{1} yapay zekâya gönderdi: {2}'),
  (RegExp(r'^Verified (.*?) request from (.*)$'), '{2} aracından gelen {1} isteği doğrulandı'),
  (RegExp(r'^Controller switched from (.*?) to (.*?)\.$'), 'Strateji değişti: {1} → {2}.'),
  (
    RegExp(
      r'^(.*?) vehicles in the network, above the critical (.*?): more vehicles now mean less traffic gets through\.$',
    ),
    'Ağda {1} araç var, kritik değerin ({2}) üstünde: araç arttıkça geçen trafik azalıyor.',
  ),
  (RegExp(r'^Lane (.*?) of (.*?) is blocked\.$'), '{2}: {1}. şerit kapalı.'),
  (
    RegExp(
      r'^(.*?) stuck vehicle\(s\) were moved by the simulator in the last minute \(a sign of a jam that would not clear\)\.$',
    ),
    'Son dakikada simülatör sıkışıp kalan {1} aracı taşıdı (çözülmeyen bir tıkanmanın işareti).',
  ),
  (
    RegExp(
      r'^Queue above threshold on the (.*?) approach of (.*?) from (.*?) still above threshold at the end of the log; peak (.*?) halting vehicles\.(.*)$',
    ),
    '{2}, {1} yaklaşımı: kuyruk {3} saatinden beri eşiğin üstünde ve kayıt sonunda hâlâ sürüyor; en çok {4} duran araç.{5}',
  ),
];

const _names = {
  'fixed_time': 'sabit planlar',
  'optimised_fixed': 'yeniden ayarlanmış planlar',
  'max_pressure': 'max-pressure',
  'actuated': 'araç uyarmalı',
  'webster': 'Webster',
  'emergency_preemption': 'yeşil dalga',
  'dqn': 'DQN',
  'ippo': 'IPPO',
  'marl': 'MARL v2',
  'sim_only': 'yalnız simülasyon',
  'forwarded': 'test düzeneğine iletildi',
  'set_controller': 'strateji değiştirme',
  'set_scenario': 'senaryo değiştirme',
  'set_speed': 'hız değiştirme',
  'set_demand': 'talep değiştirme',
  'set_shadow': 'gölge simülasyon',
  'inject_incident': 'şerit kapatma',
  'clear_incident': 'şerit açma',
  'dispatch_emergency': 'acil durum aracı gönderme',
  'reset': 'sıfırlama',
  'fire_truck': 'itfaiye',
  'ambulance': 'ambulans',
  'north': 'kuzey',
  'north-east': 'kuzeydoğu',
  'east': 'doğu',
  'south-east': 'güneydoğu',
  'south': 'güney',
  'south-west': 'güneybatı',
  'west': 'batı',
  'north-west': 'kuzeybatı',
};

/// A line of the event log in Turkish; an unknown line stays as it is.
String eventText(String text, {required bool turkish}) {
  if (!turkish) return text;
  for (final (pattern, sentence) in _events) {
    final m = pattern.firstMatch(text);
    if (m == null) continue;
    return sentence.replaceAllMapped(RegExp(r'\{(\d)\}'), (g) {
      final part = m.group(int.parse(g.group(1)!)) ?? '';
      return _names[part] ?? part;
    });
  }
  return briefingText(text, turkish: true);
}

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
