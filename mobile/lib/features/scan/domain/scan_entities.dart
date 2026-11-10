class ColorGuess {
  final String name;
  final String hex;
  final String role;
  final double confidence;

  const ColorGuess({
    required this.name,
    required this.hex,
    required this.role,
    required this.confidence,
  });

  factory ColorGuess.fromJson(Map<String, dynamic> json) {
    return ColorGuess(
      name: json['name'] as String? ?? 'Unknown',
      hex: json['hex'] as String? ?? '#888888',
      role: json['role'] as String? ?? 'primary',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class FastScanResult {
  final String garmentType;
  final String culturalCategory;
  final List<ColorGuess> colors;
  final String pattern;
  final String style;
  final String formality;
  final String season;
  final String roughFabric;
  final double confidence;
  final bool isEstimated;
  final String disclaimer;

  const FastScanResult({
    required this.garmentType,
    required this.culturalCategory,
    required this.colors,
    required this.pattern,
    required this.style,
    required this.formality,
    required this.season,
    required this.roughFabric,
    required this.confidence,
    required this.isEstimated,
    required this.disclaimer,
  });

  factory FastScanResult.fromJson(Map<String, dynamic> json) {
    final rawColors = (json['colors'] as List<dynamic>? ?? const []);
    return FastScanResult(
      garmentType: json['garment_type'] as String? ?? 'garment',
      culturalCategory: json['cultural_category'] as String? ?? 'global',
      colors: rawColors.map((c) => ColorGuess.fromJson(c as Map<String, dynamic>)).toList(),
      pattern: json['pattern'] as String? ?? 'solid',
      style: json['style'] as String? ?? 'casual',
      formality: json['formality'] as String? ?? 'smart_casual',
      season: json['season'] as String? ?? 'all_season',
      roughFabric: json['rough_fabric'] as String? ?? 'cotton',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
      isEstimated: json['is_estimated'] as bool? ?? true,
      disclaimer: json['disclaimer'] as String? ?? 'Preliminary visual estimate.',
    );
  }
}

class QualityMetricItem {
  final String name;
  final double score;
  final String label;
  final double confidence;
  final String notes;

  const QualityMetricItem({
    required this.name,
    required this.score,
    required this.label,
    required this.confidence,
    required this.notes,
  });

  factory QualityMetricItem.fromJson(String name, Map<String, dynamic> json) {
    return QualityMetricItem(
      name: name,
      score: (json['score'] as num?)?.toDouble() ?? 0.0,
      label: json['label'] as String? ?? '',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
      notes: json['notes'] as String? ?? '',
    );
  }
}

class DeepScanResult {
  final String garmentType;
  final String primaryFabric;
  final double fabricConfidence;
  final bool ocrFused;
  final String textureNotes;
  final String fabricDisclaimer;
  final double qualityOverallScore;
  final double qualityConfidence;
  final bool macroUsed;
  final List<String> qualityCaveats;
  final List<QualityMetricItem> qualityMetrics;
  final Map<String, dynamic> careGuidance;

  const DeepScanResult({
    required this.garmentType,
    required this.primaryFabric,
    required this.fabricConfidence,
    required this.ocrFused,
    required this.textureNotes,
    required this.fabricDisclaimer,
    required this.qualityOverallScore,
    required this.qualityConfidence,
    required this.macroUsed,
    required this.qualityCaveats,
    required this.qualityMetrics,
    required this.careGuidance,
  });

  factory DeepScanResult.fromJson(Map<String, dynamic> json) {
    final fabric = json['fabric'] as Map<String, dynamic>? ?? const {};
    final quality = json['quality'] as Map<String, dynamic>? ?? const {};
    const metricKeys = <String, String>{
      'weave_density': 'Weave Density',
      'pilling': 'Pilling Resistance',
      'stitching': 'Stitching',
      'drape': 'Drape',
      'sheen': 'Sheen',
      'wrinkle_tendency': 'Crease Recovery',
      'durability': 'Durability',
      'expected_wash_life': 'Expected Wash-Life',
    };

    final metrics = <QualityMetricItem>[];
    metricKeys.forEach((key, label) {
      final raw = quality[key] as Map<String, dynamic>?;
      if (raw != null) {
        metrics.add(QualityMetricItem.fromJson(label, raw));
      }
    });

    return DeepScanResult(
      garmentType: json['garment_type'] as String? ?? 'garment',
      primaryFabric: fabric['primary_fabric'] as String? ?? 'cotton',
      fabricConfidence: (fabric['confidence'] as num?)?.toDouble() ?? 0.0,
      ocrFused: fabric['ocr_fused'] as bool? ?? false,
      textureNotes: fabric['texture_notes'] as String? ?? '',
      fabricDisclaimer: fabric['disclaimer'] as String? ?? 'Estimated visually — not a lab test.',
      qualityOverallScore: (quality['overall_score'] as num?)?.toDouble() ?? 0.0,
      qualityConfidence: (quality['confidence'] as num?)?.toDouble() ?? 0.0,
      macroUsed: quality['macro_used'] as bool? ?? false,
      qualityCaveats: (quality['caveats'] as List<dynamic>? ?? const []).map((e) => e.toString()).toList(),
      qualityMetrics: metrics,
      careGuidance: json['care_guidance'] as Map<String, dynamic>? ?? const {},
    );
  }
}

class OutfitSuggestion {
  final String id;
  final String title;
  final double score;
  final double confidence;
  final List<Map<String, dynamic>> items;
  final Map<String, String> explanation;

  const OutfitSuggestion({
    required this.id,
    required this.title,
    required this.score,
    required this.confidence,
    required this.items,
    required this.explanation,
  });

  factory OutfitSuggestion.fromJson(Map<String, dynamic> json) {
    final rawExp = json['explanation'] as Map<String, dynamic>? ?? const {};
    return OutfitSuggestion(
      id: json['id'] as String? ?? '',
      title: json['title'] as String? ?? 'Outfit Idea',
      score: (json['score'] as num?)?.toDouble() ?? 0.0,
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
      items: (json['items'] as List<dynamic>? ?? const [])
          .map((e) => Map<String, dynamic>.from(e as Map))
          .toList(),
      explanation: rawExp.map((k, v) => MapEntry(k, v.toString())),
    );
  }
}

class ScanModel {
  final String scanId;
  final String? garmentId;
  final String status;
  final bool exifStripped;
  final FastScanResult? fastResult;
  final DeepScanResult? deepResult;
  final List<OutfitSuggestion> outfits;
  final Map<String, dynamic> timingsMs;

  const ScanModel({
    required this.scanId,
    this.garmentId,
    required this.status,
    required this.exifStripped,
    this.fastResult,
    this.deepResult,
    this.outfits = const [],
    this.timingsMs = const {},
  });

  factory ScanModel.fromJson(Map<String, dynamic> json) {
    final fast = json['fast_result'] as Map<String, dynamic>?;
    final deep = json['deep_result'] as Map<String, dynamic>?;
    final rawOutfits = json['outfits'] as List<dynamic>? ?? const [];
    return ScanModel(
      scanId: json['scan_id'] as String? ?? '',
      garmentId: (json['garment_id'] as String?) ?? (deep?['garment_id'] as String?),
      status: json['status'] as String? ?? 'pending',
      exifStripped: json['exif_stripped'] as bool? ?? true,
      fastResult: fast != null ? FastScanResult.fromJson(fast) : null,
      deepResult: deep != null ? DeepScanResult.fromJson(deep) : null,
      outfits: rawOutfits.map((o) => OutfitSuggestion.fromJson(o as Map<String, dynamic>)).toList(),
      timingsMs: json['timings_ms'] as Map<String, dynamic>? ?? const {},
    );
  }
}
