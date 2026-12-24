import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Choices of the person holding the phone, kept on the device.
class Settings extends ChangeNotifier {
  Settings([this._prefs]) {
    turkish = _prefs?.getBool('turkish') ?? PlatformDispatcher.instance.locale.languageCode == 'tr';
    themeMode = ThemeMode.values[(_prefs?.getInt('theme') ?? 0).clamp(0, 2)];
    presentation = _prefs?.getBool('presentation') ?? true;
  }

  final SharedPreferences? _prefs;

  late bool turkish;
  late ThemeMode themeMode;

  /// Hides the outages of synthetic cameras in the event list.
  late bool presentation;

  void setTurkish(bool v) {
    turkish = v;
    _prefs?.setBool('turkish', v);
    notifyListeners();
  }

  void setThemeMode(ThemeMode v) {
    themeMode = v;
    _prefs?.setInt('theme', v.index);
    notifyListeners();
  }

  void setPresentation(bool v) {
    presentation = v;
    _prefs?.setBool('presentation', v);
    notifyListeners();
  }
}
