import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/theme/app_theme.dart';
import 'features/onboarding/domain/consent_state.dart';
import 'features/onboarding/presentation/auth_screen.dart';
import 'features/onboarding/presentation/onboarding_screen.dart';
import 'features/scan/presentation/capture_screen.dart';
import 'features/wardrobe/presentation/outfit_builder_screen.dart';
import 'features/wardrobe/presentation/wardrobe_screen.dart';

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
      home = const MainShellScreen();
    }

    return MaterialApp(
      title: 'DrapeAI',
      debugShowCheckedModeBanner: false,
      theme: DrapeTheme.light(),
      home: home,
    );
  }
}

class MainShellScreen extends StatefulWidget {
  const MainShellScreen({super.key});

  @override
  State<MainShellScreen> createState() => _MainShellScreenState();
}

class _MainShellScreenState extends State<MainShellScreen> {
  int _tabIndex = 0;

  @override
  Widget build(BuildContext context) {
    const pages = <Widget>[
      CaptureScreen(),
      WardrobeScreen(),
      OutfitBuilderScreen(),
    ];

    return Scaffold(
      body: IndexedStack(index: _tabIndex, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.camera_alt_outlined), label: 'Scan'),
          NavigationDestination(icon: Icon(Icons.checkroom_outlined), label: 'Wardrobe'),
          NavigationDestination(icon: Icon(Icons.style_outlined), label: 'Builder'),
        ],
      ),
    );
  }
}
