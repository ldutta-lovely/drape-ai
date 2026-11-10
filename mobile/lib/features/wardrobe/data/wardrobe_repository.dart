import '../../../core/network/api_client.dart';
import '../../scan/domain/scan_entities.dart';
import '../domain/wardrobe_entities.dart';

abstract class WardrobeRepository {
  Future<List<WardrobeGarment>> listGarments({String? culturalCategory, String? query});
  Future<WardrobeGarment> saveGarment({required String garmentId, String? notes});
  Future<void> removeGarment(String garmentId);
  Future<WardrobeOutfitsResult> generateFromWardrobe({
    String? anchorGarmentId,
    String? occasion,
    String? season,
  });
  Future<OutfitSuggestion> buildOutfit({
    required List<String> garmentIds,
    String? title,
    String? occasion,
    String? season,
  });
  Future<void> sendFeedback({required String outfitId, required String action});
}

class HttpWardrobeRepository implements WardrobeRepository {
  final DrapeApiClient _api;

  HttpWardrobeRepository(this._api);

  @override
  Future<List<WardrobeGarment>> listGarments({String? culturalCategory, String? query}) async {
    final json = await _api.listWardrobeGarments(
      culturalCategory: culturalCategory,
      query: query,
    );
    final raw = (json['items'] as List<dynamic>? ?? const []);
    return raw.map((e) => WardrobeGarment.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  Future<WardrobeGarment> saveGarment({required String garmentId, String? notes}) async {
    final json = await _api.saveToWardrobe(garmentId: garmentId, notes: notes);
    return WardrobeGarment.fromJson(json);
  }

  @override
  Future<void> removeGarment(String garmentId) => _api.removeFromWardrobe(garmentId);

  @override
  Future<WardrobeOutfitsResult> generateFromWardrobe({
    String? anchorGarmentId,
    String? occasion,
    String? season,
  }) async {
    final json = await _api.generateOutfitsFromWardrobe(
      anchorGarmentId: anchorGarmentId,
      occasion: occasion,
      season: season,
    );
    final raw = (json['items'] as List<dynamic>? ?? const []);
    return WardrobeOutfitsResult(
      outfits: raw.map((e) => OutfitSuggestion.fromJson(e as Map<String, dynamic>)).toList(),
      feedbackApplied: json['feedback_applied'] as bool? ?? false,
    );
  }

  @override
  Future<OutfitSuggestion> buildOutfit({
    required List<String> garmentIds,
    String? title,
    String? occasion,
    String? season,
  }) async {
    final json = await _api.buildCustomOutfit(
      garmentIds: garmentIds,
      title: title,
      occasion: occasion,
      season: season,
    );
    return OutfitSuggestion.fromJson(json);
  }

  @override
  Future<void> sendFeedback({required String outfitId, required String action}) async {
    await _api.submitOutfitFeedback(outfitId: outfitId, action: action);
  }
}
