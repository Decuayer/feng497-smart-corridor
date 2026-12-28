import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:smart_corridor/i18n.dart';
import 'package:smart_corridor/twin.dart';

void main() {
  test('every text used in lib/ has a Turkish translation', () {
    final used = <String>{
      ...controllerNames.values,
      ...issuerNames.values,
      ...scenarioNames.values,
      ...ambulanceRoutes.values,
    };
    // the first string literal of t(...) / tr(...), also over a line break
    final call = RegExp(r"\.tr?\(\s*'((?:[^'\\]|\\.)*)'", multiLine: true);
    for (final f in Directory('lib').listSync(recursive: true).whereType<File>()) {
      used.addAll(
        call.allMatches(f.readAsStringSync()).map((m) => m[1]!).where((k) => !k.startsWith(r'$')),
      );
    }
    expect(used.length, greaterThan(100));
    expect(used.where((k) => !turkish.containsKey(k)).toList(), isEmpty);
  });

  test('translations keep their placeholders', () {
    int n(String s) => '{}'.allMatches(s).length;
    expect([
      for (final e in turkish.entries)
        if (n(e.key) != n(e.value)) e.key,
    ], isEmpty);
  });

  test('arguments fill the placeholders in order', () {
    expect(translate('{} stale, {} offline', true, [1, 2]), '1 gecikmeli, 2 çevrimdışı');
  });
}
