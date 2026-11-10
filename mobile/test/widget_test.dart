import 'package:drapeai_mobile/features/onboarding/domain/consent_state.dart';
import 'package:drapeai_mobile/features/onboarding/presentation/onboarding_screen.dart';
import 'package:drapeai_mobile/features/scan/domain/scan_entities.dart';
import 'package:drapeai_mobile/features/scan/presentation/widgets/outfit_card.dart';
import 'package:drapeai_mobile/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('DrapeAIApp starts on AuthScreen when unauthenticated', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: DrapeAIApp()));
    expect(find.text('DrapeAI'), findsOneWidget);
    expect(find.text('Continue (Dev Sign-In)'), findsOneWidget);
  });

  testWidgets('OnboardingConsentScreen defaults ML training opt-in to false', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: MaterialApp(home: OnboardingConsentScreen())));
    expect(find.text('Privacy by Design (DPDP Act & GDPR)'), findsOneWidget);
    final switches = tester.widgetList<SwitchListTile>(find.byType(SwitchListTile)).toList();
    expect(switches.length, 3);
    expect(switches[0].value, isTrue);
    expect(switches[1].value, isFalse);
    expect(switches[2].value, isFalse);
  });

  testWidgets('OutfitCard expands Why this works explanation', (tester) async {
    const outfit = OutfitSuggestion(
      id: 'out-1',
      title: 'Structured Heritage Layering',
      score: 0.91,
      confidence: 0.91,
      items: [
        {'garment_type': 'nehru_jacket', 'color': 'Warm Oatmeal', 'fabric': 'tussar'},
      ],
      explanation: {
        'overall_summary': 'Balanced khadi and tussar contrast.',
        'color': 'Indigo anchors cleanly against Warm Oatmeal.',
        'texture_contrast': 'Slub khadi pairs with dry tussar.',
        'silhouette_proportion': 'Structured shoulder line frames kurta.',
        'formality': 'Fits festive gatherings.',
        'season': 'Comfortable for summer evenings.',
      },
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: OutfitCard(outfit: outfit, onFeedback: (_) {}),
        ),
      ),
    );

    expect(find.text('Structured Heritage Layering'), findsOneWidget);
    expect(find.text('Why this works'), findsOneWidget);
    await tester.tap(find.text('Why this works'));
    await tester.pumpAndSettle();
    expect(find.text('Indigo anchors cleanly against Warm Oatmeal.'), findsOneWidget);
  });
}
