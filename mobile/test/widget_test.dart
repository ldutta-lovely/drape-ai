import 'package:drapeai_mobile/features/onboarding/presentation/onboarding_screen.dart';
import 'package:drapeai_mobile/features/scan/domain/scan_entities.dart';
import 'package:drapeai_mobile/features/scan/presentation/widgets/outfit_card.dart';
import 'package:drapeai_mobile/features/wardrobe/application/wardrobe_controller.dart';
import 'package:drapeai_mobile/features/wardrobe/data/wardrobe_repository.dart';
import 'package:drapeai_mobile/features/wardrobe/domain/wardrobe_entities.dart';
import 'package:drapeai_mobile/features/wardrobe/presentation/outfit_builder_screen.dart';
import 'package:drapeai_mobile/features/wardrobe/presentation/wardrobe_screen.dart';
import 'package:drapeai_mobile/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _StubWardrobeRepo implements WardrobeRepository {
  @override
  Future<List<WardrobeGarment>> listGarments({String? culturalCategory, String? query}) async => const [
        WardrobeGarment(
          id: 'g-1',
          garmentType: 'kurta',
          culturalCategory: 'south_asian',
          colors: [ColorGuess(name: 'Indigo', hex: '#243668', role: 'primary', confidence: 0.9)],
          pattern: 'solid',
          formality: 'smart_casual',
          season: 'summer',
          primaryFabric: 'khadi',
          fabricConfidence: 0.85,
          qualityOverallScore: 4.1,
          qualityConfidence: 0.78,
        ),
        WardrobeGarment(
          id: 'g-2',
          garmentType: 'trousers',
          culturalCategory: 'global',
          colors: [ColorGuess(name: 'Ecru', hex: '#EDE8DC', role: 'primary', confidence: 0.9)],
          pattern: 'solid',
          formality: 'smart_casual',
          season: 'summer',
          primaryFabric: 'linen',
          fabricConfidence: 0.86,
          qualityOverallScore: 4.0,
          qualityConfidence: 0.79,
        ),
      ];

  @override
  Future<WardrobeGarment> saveGarment({required String garmentId, String? notes}) async => (await listGarments()).first;

  @override
  Future<void> removeGarment(String garmentId) async {}

  @override
  Future<WardrobeOutfitsResult> generateFromWardrobe({String? anchorGarmentId, String? occasion, String? season}) async =>
      const WardrobeOutfitsResult(outfits: []);

  @override
  Future<OutfitSuggestion> buildOutfit({
    required List<String> garmentIds,
    String? title,
    String? occasion,
    String? season,
  }) async =>
      const OutfitSuggestion(
        id: 'built-1',
        title: 'Khadi & Linen Pairing',
        score: 0.9,
        confidence: 0.9,
        items: [],
        explanation: {'overall_summary': 'Clean contrast.'},
      );

  @override
  Future<void> sendFeedback({required String outfitId, required String action}) async {}
}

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

  testWidgets('OutfitCard supports Why this works and all 4 feedback actions', (tester) async {
    final actions = <String>[];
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
          body: OutfitCard(outfit: outfit, onFeedback: actions.add),
        ),
      ),
    );

    expect(find.text('Structured Heritage Layering'), findsOneWidget);
    await tester.tap(find.text('Why this works'));
    await tester.pumpAndSettle();
    expect(find.text('Indigo anchors cleanly against Warm Oatmeal.'), findsOneWidget);

    for (final label in ['Like', 'Dislike', 'Save', 'Wear']) {
      await tester.tap(find.text(label));
    }
    expect(actions, ['like', 'dislike', 'save', 'wear']);
  });

  testWidgets('WardrobeScreen renders saved garments grid and filter chips', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [wardrobeRepositoryProvider.overrideWithValue(_StubWardrobeRepo())],
        child: const MaterialApp(home: WardrobeScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('My Wardrobe'), findsOneWidget);
    expect(find.text('KURTA'), findsOneWidget);
    expect(find.text('TROUSERS'), findsOneWidget);
    expect(find.text('South Asian'), findsOneWidget);
  });

  testWidgets('OutfitBuilderScreen enables build after selecting 2 garments', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [wardrobeRepositoryProvider.overrideWithValue(_StubWardrobeRepo())],
        child: const MaterialApp(home: OutfitBuilderScreen()),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('KURTA'));
    await tester.tap(find.text('TROUSERS'));
    await tester.pumpAndSettle();
    expect(find.text('Check Compatibility & Build Outfit (2)'), findsOneWidget);
  });
}
