import '../../scan/domain/scan_entities.dart';

class WardrobeGarment {
  final String id;
  final String? wardrobeId;
  final String? scanId;
  final String garmentType;
  final String culturalCategory;
  final List<ColorGuess> colors;
  final String pattern;
  final String formality;
  final String season;
  final String primaryFabric;
  final double fabricConfidence;
  final double qualityOverallScore;
  final double qualityConfidence;
  final String? primaryImageUrl;
  final String? notes;

  const WardrobeGarment({
    required this.id,
    this.wardrobeId,
    this.scanId,
    required this.garmentType,
    required this.culturalCategory,
    required this.colors,
    required this.pattern,
    required this.formality,
    required this.season,
    required this.primaryFabric,
    required this.fabricConfidence,
    required this.qualityOverallScore,
    required this.qualityConfidence,
    this.primaryImageUrl,
    this.notes,
  });

  String get displayColor => colors.isNotEmpty ? colors.first.name : 'Neutral';

  factory WardrobeGarment.fromJson(Map<String, dynamic> json) {
    final rawColors = (json['colors'] as List<dynamic>? ?? const []);
    final urls = (json['image_urls'] as Map<String, dynamic>? ?? const {});
    return WardrobeGarment(
      id: json['id'] as String? ?? '',
      wardrobeId: json['wardrobe_id'] as String?,
      scanId: json['scan_id'] as String?,
      garmentType: json['garment_type'] as String? ?? 'garment',
      culturalCategory: json['cultural_category'] as String? ?? 'global',
      colors: rawColors.map((c) => ColorGuess.fromJson(c as Map<String, dynamic>)).toList(),
      pattern: json['pattern'] as String? ?? 'solid',
      formality: json['formality'] as String? ?? 'smart_casual',
      season: json['season'] as String? ?? 'all_season',
      primaryFabric: json['primary_fabric'] as String? ?? 'cotton',
      fabricConfidence: (json['fabric_confidence'] as num?)?.toDouble() ?? 0.0,
      qualityOverallScore: (json['quality_overall_score'] as num?)?.toDouble() ?? 0.0,
      qualityConfidence: (json['quality_confidence'] as num?)?.toDouble() ?? 0.0,
      primaryImageUrl: urls['primary'] as String?,
      notes: json['notes'] as String?,
    );
  }
}

class WardrobeOutfitsResult {
  final List<OutfitSuggestion> outfits;
  final bool feedbackApplied;

  const WardrobeOutfitsResult({
    required this.outfits,
    this.feedbackApplied = false,
  });
}
