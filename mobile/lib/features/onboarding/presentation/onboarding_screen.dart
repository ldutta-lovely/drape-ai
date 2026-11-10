import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../domain/consent_state.dart';

class OnboardingConsentScreen extends ConsumerStatefulWidget {
  const OnboardingConsentScreen({super.key});

  @override
  ConsumerState<OnboardingConsentScreen> createState() => _OnboardingConsentScreenState();
}

class _OnboardingConsentScreenState extends ConsumerState<OnboardingConsentScreen> {
  bool _essentialProcessing = true;
  bool _mlTrainingOptIn = false;
  bool _analyticsOptIn = false;

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authConsentProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Your Privacy & Consent')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Privacy by Design (DPDP Act & GDPR)',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      '• Your photos stay private and are served only via short-lived signed URLs.\n'
                      '• EXIF camera & GPS location metadata are stripped before storage.\n'
                      '• Fabric and quality outputs are visual estimates with confidence scores, never lab tests.\n'
                      '• You can export or permanently delete all your data anytime in Settings.',
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            SwitchListTile(
              title: const Text('Essential Garment Analysis (Required)'),
              subtitle: const Text('Process uploaded garment photos to identify attributes, estimated quality, care tips, and outfits.'),
              value: _essentialProcessing,
              onChanged: (v) => setState(() => _essentialProcessing = v),
            ),
            const Divider(),
            SwitchListTile(
              title: const Text('Help Improve Textile Models (Optional Opt-In)'),
              subtitle: const Text('Allow anonymized, EXIF-stripped garment samples to improve South Asian & global weave accuracy. Off by default.'),
              value: _mlTrainingOptIn,
              onChanged: (v) => setState(() => _mlTrainingOptIn = v),
            ),
            const Divider(),
            SwitchListTile(
              title: const Text('Product Telemetry (Optional Opt-In)'),
              subtitle: const Text('Share anonymous crash & latency metrics to improve scan speed.'),
              value: _analyticsOptIn,
              onChanged: (v) => setState(() => _analyticsOptIn = v),
            ),
            const SizedBox(height: 20),
            if (state.error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Text(state.error!, style: const TextStyle(color: Colors.red)),
              ),
            ElevatedButton(
              onPressed: (!_essentialProcessing || state.isBusy)
                  ? null
                  : () async {
                      await ref.read(authConsentProvider.notifier).saveConsent(
                            essentialProcessing: _essentialProcessing,
                            mlTrainingOptIn: _mlTrainingOptIn,
                            analyticsOptIn: _analyticsOptIn,
                          );
                    },
              child: state.isBusy
                  ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Text('Save Preferences & Continue'),
            ),
          ],
        ),
      ),
    );
  }
}
