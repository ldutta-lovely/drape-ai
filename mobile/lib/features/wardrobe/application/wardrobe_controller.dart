import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../onboarding/domain/consent_state.dart';
import '../../scan/domain/scan_entities.dart';
import '../data/wardrobe_repository.dart';
import '../domain/wardrobe_entities.dart';

class WardrobeState {
  final List<WardrobeGarment> garments;
  final List<OutfitSuggestion> ownOutfits;
  final OutfitSuggestion? builtOutfit;
  final Set<String> builderSelectedIds;
  final Set<String> savedGarmentIds;
  final String? activeCategoryFilter;
  final bool feedbackApplied;
  final bool isLoading;
  final String? error;

  const WardrobeState({
    this.garments = const [],
    this.ownOutfits = const [],
    this.builtOutfit,
    this.builderSelectedIds = const {},
    this.savedGarmentIds = const {},
    this.activeCategoryFilter,
    this.feedbackApplied = false,
    this.isLoading = false,
    this.error,
  });

  WardrobeState copyWith({
    List<WardrobeGarment>? garments,
    List<OutfitSuggestion>? ownOutfits,
    OutfitSuggestion? builtOutfit,
    Set<String>? builderSelectedIds,
    Set<String>? savedGarmentIds,
    String? activeCategoryFilter,
    bool clearCategoryFilter = false,
    bool? feedbackApplied,
    bool? isLoading,
    String? error,
  }) {
    return WardrobeState(
      garments: garments ?? this.garments,
      ownOutfits: ownOutfits ?? this.ownOutfits,
      builtOutfit: builtOutfit ?? this.builtOutfit,
      builderSelectedIds: builderSelectedIds ?? this.builderSelectedIds,
      savedGarmentIds: savedGarmentIds ?? this.savedGarmentIds,
      activeCategoryFilter: clearCategoryFilter ? null : (activeCategoryFilter ?? this.activeCategoryFilter),
      feedbackApplied: feedbackApplied ?? this.feedbackApplied,
      isLoading: isLoading ?? this.isLoading,
      error: error,
    );
  }
}

final wardrobeRepositoryProvider = Provider<WardrobeRepository>((ref) {
  return HttpWardrobeRepository(ref.watch(apiClientProvider));
});

class WardrobeController extends StateNotifier<WardrobeState> {
  final WardrobeRepository _repo;

  WardrobeController(this._repo) : super(const WardrobeState());

  Future<void> loadGarments({String? culturalCategory, String? query}) async {
    state = state.copyWith(
      isLoading: true,
      error: null,
      activeCategoryFilter: culturalCategory,
      clearCategoryFilter: culturalCategory == null,
    );
    try {
      final list = await _repo.listGarments(culturalCategory: culturalCategory, query: query);
      final savedIds = list.map((g) => g.id).toSet();
      state = state.copyWith(
        garments: list,
        savedGarmentIds: {...state.savedGarmentIds, ...savedIds},
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
    }
  }

  Future<void> saveScannedGarment(String garmentId, {String? notes}) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final saved = await _repo.saveGarment(garmentId: garmentId, notes: notes);
      final updated = [saved, ...state.garments.where((g) => g.id != saved.id)];
      state = state.copyWith(
        garments: updated,
        savedGarmentIds: {...state.savedGarmentIds, saved.id},
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
    }
  }

  Future<void> removeGarment(String garmentId) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      await _repo.removeGarment(garmentId);
      final remaining = state.garments.where((g) => g.id != garmentId).toList();
      final nextSaved = Set<String>.from(state.savedGarmentIds)..remove(garmentId);
      final nextSelected = Set<String>.from(state.builderSelectedIds)..remove(garmentId);
      state = state.copyWith(
        garments: remaining,
        savedGarmentIds: nextSaved,
        builderSelectedIds: nextSelected,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
    }
  }

  Future<void> generateOutfitsFromOwn({String? anchorGarmentId, String? occasion, String? season}) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final res = await _repo.generateFromWardrobe(
        anchorGarmentId: anchorGarmentId,
        occasion: occasion,
        season: season,
      );
      state = state.copyWith(
        ownOutfits: res.outfits,
        feedbackApplied: res.feedbackApplied,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
    }
  }

  void toggleBuilderSelection(String garmentId) {
    final next = Set<String>.from(state.builderSelectedIds);
    if (next.contains(garmentId)) {
      next.remove(garmentId);
    } else if (next.length < 6) {
      next.add(garmentId);
    }
    state = state.copyWith(builderSelectedIds: next);
  }

  Future<void> buildCustomOutfit({String? title, String? occasion, String? season}) async {
    if (state.builderSelectedIds.length < 2) return;
    state = state.copyWith(isLoading: true, error: null);
    try {
      final built = await _repo.buildOutfit(
        garmentIds: state.builderSelectedIds.toList(),
        title: title,
        occasion: occasion,
        season: season,
      );
      state = state.copyWith(builtOutfit: built, isLoading: false);
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
    }
  }

  Future<void> sendFeedback(String outfitId, String action) async {
    await _repo.sendFeedback(outfitId: outfitId, action: action);
  }
}

final wardrobeControllerProvider = StateNotifierProvider<WardrobeController, WardrobeState>((ref) {
  return WardrobeController(ref.watch(wardrobeRepositoryProvider));
});
