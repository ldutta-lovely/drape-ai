import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/theme/app_theme.dart';
import 'features/onboarding/domain/consent_state.dart';
import 'features/onboarding/presentation/auth_screen.dart';
import 'features/onboarding/presentation/onboarding_screen.dart';
import 'features/scan/presentation/capture_screen.dart';

void main() {
  runApp(const ProviderScope(child: DrapeAIApp()));
}

class DrapeAIApp extends ConsumerWidget {
  const DrapeAIApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authConsentProvider);

    Widget home;
    if (!auth.isAuthenticated) {
      home = const AuthScreen();
    } else if (!auth.hasEssentialConsent) {
      home = const OnboardingConsentScreen();
    } else {
      home = const CaptureScreen();
    }

    return MaterialApp(
      title: 'DrapeAI',
      debugShowCheckedModeBanner: false,
      theme: DrapeTheme.light(),
      home: home,
    );
  }
}
