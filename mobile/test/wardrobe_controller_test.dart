import 'package:drapeai_mobile/features/scan/domain/scan_entities.dart';
import 'package:drapeai_mobile/features/wardrobe/application/wardrobe_controller.dart';
import 'package:drapeai_mobile/features/wardrobe/data/wardrobe_repository.dart';
import 'package:drapeai_mobile/features/wardrobe/domain/wardrobe_entities.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeWardrobeRepo implements WardrobeRepository {
  final List<WardrobeGarment> _items = [
    const WardrobeGarment(
      id: 'g-kurta',
      garmentType: 'kurta',
      culturalCategory: 'south_asian',
      colors: [ColorGuess(name: 'Indigo Navy', hex: '#243668', role: 'primary', confidence: 0.9)],
      pattern: 'block_print',
      formality: 'smart_casual',
      season: 'summer',
      primaryFabric: 'khadi',
      fabricConfidence: 0.86,
      qualityOverallScore: 4.1,
      qualityConfidence: 0.78,
    ),
    const WardrobeGarment(
      id: 'g-trousers',
      garmentType: 'trousers',
      culturalCategory: 'global',
      colors: [ColorGuess(name: 'Off White', hex: '#F4F1EA', role: 'primary', confidence: 0.9)],
      pattern: 'solid',
      formality: 'smart_casual',
      season: 'summer',
      primaryFabric: 'linen',
      fabricConfidence: 0.88,
      qualityOverallScore: 4.2,
      qualityConfidence: 0.80,
    ),
  ];

  @override
  Future<List<WardrobeGarment>> listGarments({String? culturalCategory, String? query}) async {
    return _items.where((g) => culturalCategory == null || g.culturalCategory == culturalCategory).toList();
  }

  @override
  Future<WardrobeGarment> saveGarment({required String garmentId, String? notes}) async {
    return _items.first;
  }

  @override
  Future<void> removeGarment(String garmentId) async {
    _items.removeWhere((g) => g.id == garmentId);
  }

  @override
  Future<WardrobeOutfitsResult> generateFromWardrobe({
    String? anchorGarmentId,
    String? occasion,
    String? season,
  }) async {
    return const WardrobeOutfitsResult(
      feedbackApplied: true,
      outfits: [
        OutfitSuggestion(
          id: 'out-own-1',
          title: 'Indigo Navy Kurta + Off White Trousers',
          score: 0.92,
          confidence: 0.92,
          items: [
            {'garment_type': 'trousers', 'color': 'Off White', 'fabric': 'linen', 'source': 'wardrobe'},
          ],
          explanation: {'overall_summary': 'Khadi and linen create breathable warm-weather texture contrast.'},
        ),
      ],
    );
  }

  @override
  Future<OutfitSuggestion> buildOutfit({
    required List<String> garmentIds,
    String? title,
    String? occasion,
    String? season,
  }) async {
    return OutfitSuggestion(
      id: 'built-1',
      title: title ?? 'Custom Pairing',
      score: 0.89,
      confidence: 0.89,
      items: const [],
      explanation: const {'overall_summary': 'Balanced custom outfit.'},
    );
  }

  @override
  Future<void> sendFeedback({required String outfitId, required String action}) async {}
}

void main() {
  test('WardrobeController loads garments, generates owned outfits, and builds custom outfit', () async {
    final ctrl = WardrobeController(_FakeWardrobeRepo());

    await ctrl.loadGarments();
    expect(ctrl.state.garments.length, 2);

    await ctrl.generateOutfitsFromOwn(anchorGarmentId: 'g-kurta');
    expect(ctrl.state.ownOutfits.length, 1);
    expect(ctrl.state.feedbackApplied, isTrue);

    ctrl.toggleBuilderSelection('g-kurta');
    ctrl.toggleBuilderSelection('g-trousers');
    expect(ctrl.state.builderSelectedIds.length, 2);

    await ctrl.buildCustomOutfit(title: 'Summer Kurta Set');
    expect(ctrl.state.builtOutfit?.title, 'Summer Kurta Set');
  });
}
