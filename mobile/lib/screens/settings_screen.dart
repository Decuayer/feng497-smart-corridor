import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../i18n.dart';
import '../settings.dart';
import '../widgets.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = context.watch<Settings>();
    return Scaffold(
      appBar: AppBar(title: Text(context.t('Settings'))),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const ProvenanceBar(),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(12),
              children: [
                SectionTitle(context.t('Language')),
                Wrap(
                  spacing: 8,
                  children: [
                    ChoiceChip(
                      label: const Text('Türkçe'),
                      selected: s.turkish,
                      onSelected: (_) => s.setTurkish(true),
                    ),
                    ChoiceChip(
                      label: const Text('English'),
                      selected: !s.turkish,
                      onSelected: (_) => s.setTurkish(false),
                    ),
                  ],
                ),
                SectionTitle(context.t('Appearance')),
                Wrap(
                  spacing: 8,
                  children: [
                    for (final (mode, name) in const [
                      (ThemeMode.system, 'System'),
                      (ThemeMode.light, 'Light'),
                      (ThemeMode.dark, 'Dark'),
                    ])
                      ChoiceChip(
                        label: Text(context.t(name)),
                        selected: s.themeMode == mode,
                        onSelected: (_) => s.setThemeMode(mode),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(context.t('Presentation mode')),
                  subtitle: Text(context.t('Hides the outages of synthetic cameras.')),
                  value: s.presentation,
                  onChanged: s.setPresentation,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
