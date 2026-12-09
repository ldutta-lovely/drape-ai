// GENERATED CODE - DO NOT MODIFY BY HAND.
// Source: FastAPI /v1/openapi.json via infra/scripts/generate_openapi_client.py

// ignore_for_file: public_member_api_docs, sort_constructors_first, camel_case_types

class AuthProvidersResponse {
  final String authProvider;
  final bool devAuthEnabled;
  final String? supabaseUrl;
  final String? supabaseAnonKey;
  final String? firebaseProjectId;
  final String? firebaseApiKey;

  const AuthProvidersResponse({
    required this.authProvider,
    required this.devAuthEnabled,
    this.supabaseUrl,
    this.supabaseAnonKey,
    this.firebaseProjectId,
    this.firebaseApiKey,
  });

  factory AuthProvidersResponse.fromJson(Map<String, dynamic> json) {
    return AuthProvidersResponse(
      authProvider: json['auth_provider'] as String,
      devAuthEnabled: json['dev_auth_enabled'] as bool,
      supabaseUrl: json['supabase_url'] as String?,
      supabaseAnonKey: json['supabase_anon_key'] as String?,
      firebaseProjectId: json['firebase_project_id'] as String?,
      firebaseApiKey: json['firebase_api_key'] as String?,
    );
  }
}

class AuthenticatedUserResponse {
  final String userId;
  final String? email;
  final String authProvider;
  final bool hasEssentialConsent;
  final bool mlTrainingOptIn;
  final bool analyticsOptIn;

  const AuthenticatedUserResponse({
    required this.userId,
    this.email,
    required this.authProvider,
    required this.hasEssentialConsent,
    required this.mlTrainingOptIn,
    required this.analyticsOptIn,
  });

  factory AuthenticatedUserResponse.fromJson(Map<String, dynamic> json) {
    return AuthenticatedUserResponse(
      userId: json['user_id'] as String,
      email: json['email'] as String?,
      authProvider: json['auth_provider'] as String,
      hasEssentialConsent: json['has_essential_consent'] as bool,
      mlTrainingOptIn: json['ml_training_opt_in'] as bool,
      analyticsOptIn: json['analytics_opt_in'] as bool,
    );
  }
}

class Body_create_scan_v1_scans_post {
  final String primaryImage;
  final String? macroImage;
  final String? labelImage;
  final String? occasion;
  final String? season;
  final String? weather;
  final String? notes;
  final bool? saveToWardrobe;

  const Body_create_scan_v1_scans_post({
    required this.primaryImage,
    this.macroImage,
    this.labelImage,
    this.occasion,
    this.season,
    this.weather,
    this.notes,
    this.saveToWardrobe,
  });

  factory Body_create_scan_v1_scans_post.fromJson(Map<String, dynamic> json) {
    return Body_create_scan_v1_scans_post(
      primaryImage: json['primary_image'] as String,
      macroImage: json['macro_image'] as String?,
      labelImage: json['label_image'] as String?,
      occasion: json['occasion'] as String?,
      season: json['season'] as String?,
      weather: json['weather'] as String?,
      notes: json['notes'] as String?,
      saveToWardrobe: json['save_to_wardrobe'] as bool?,
    );
  }
}

class BuildOutfitRequest {
  final List<String> garmentIds;
  final String? title;
  final String? occasion;
  final String? season;
  final String? weather;

  const BuildOutfitRequest({
    required this.garmentIds,
    this.title,
    this.occasion,
    this.season,
    this.weather,
  });

  factory BuildOutfitRequest.fromJson(Map<String, dynamic> json) {
    return BuildOutfitRequest(
      garmentIds: json['garment_ids'] == null ? const [] : (json['garment_ids'] as List<dynamic>).map((e) => e as String).toList(),
      title: json['title'] as String?,
      occasion: json['occasion'] as String?,
      season: json['season'] as String?,
      weather: json['weather'] as String?,
    );
  }
}

class CareGuidance {
  final String washing;
  final String drying;
  final String ironing;
  final String storage;
  final List<String>? specialWarnings;
  final String fabricBasis;

  const CareGuidance({
    required this.washing,
    required this.drying,
    required this.ironing,
    required this.storage,
    this.specialWarnings,
    required this.fabricBasis,
  });

  factory CareGuidance.fromJson(Map<String, dynamic> json) {
    return CareGuidance(
      washing: json['washing'] as String,
      drying: json['drying'] as String,
      ironing: json['ironing'] as String,
      storage: json['storage'] as String,
      specialWarnings: json['special_warnings'] == null ? null : (json['special_warnings'] as List<dynamic>).map((e) => e as String).toList(),
      fabricBasis: json['fabric_basis'] as String,
    );
  }
}

class ColorItem {
  final String name;
  final String hex;
  final String? role;
  final double confidence;

  const ColorItem({
    required this.name,
    required this.hex,
    this.role,
    required this.confidence,
  });

  factory ColorItem.fromJson(Map<String, dynamic> json) {
    return ColorItem(
      name: json['name'] as String,
      hex: json['hex'] as String,
      role: json['role'] as String?,
      confidence: (json['confidence'] as num).toDouble(),
    );
  }
}

class ConsentRequest {
  final String? policyVersion;
  final bool essentialProcessing;
  final bool? mlTrainingOptIn;
  final bool? analyticsOptIn;

  const ConsentRequest({
    this.policyVersion,
    required this.essentialProcessing,
    this.mlTrainingOptIn,
    this.analyticsOptIn,
  });

  factory ConsentRequest.fromJson(Map<String, dynamic> json) {
    return ConsentRequest(
      policyVersion: json['policy_version'] as String?,
      essentialProcessing: json['essential_processing'] as bool,
      mlTrainingOptIn: json['ml_training_opt_in'] as bool?,
      analyticsOptIn: json['analytics_opt_in'] as bool?,
    );
  }
}

class ConsentResponse {
  final String id;
  final String policyVersion;
  final bool essentialProcessing;
  final bool mlTrainingOptIn;
  final bool analyticsOptIn;
  final String consentedAt;

  const ConsentResponse({
    required this.id,
    required this.policyVersion,
    required this.essentialProcessing,
    required this.mlTrainingOptIn,
    required this.analyticsOptIn,
    required this.consentedAt,
  });

  factory ConsentResponse.fromJson(Map<String, dynamic> json) {
    return ConsentResponse(
      id: json['id'] as String,
      policyVersion: json['policy_version'] as String,
      essentialProcessing: json['essential_processing'] as bool,
      mlTrainingOptIn: json['ml_training_opt_in'] as bool,
      analyticsOptIn: json['analytics_opt_in'] as bool,
      consentedAt: json['consented_at'] as String,
    );
  }
}

class DataExportResponse {
  final String exportedAt;
  final Map<String, dynamic> user;
  final Map<String, dynamic>? profile;
  final List<Map<String, dynamic>> consents;
  final List<Map<String, dynamic>> scans;
  final List<Map<String, dynamic>> garments;
  final List<Map<String, dynamic>> outfits;
  final List<Map<String, dynamic>> feedback;

  const DataExportResponse({
    required this.exportedAt,
    required this.user,
    this.profile,
    required this.consents,
    required this.scans,
    required this.garments,
    required this.outfits,
    required this.feedback,
  });

  factory DataExportResponse.fromJson(Map<String, dynamic> json) {
    return DataExportResponse(
      exportedAt: json['exported_at'] as String,
      user: (json['user'] as Map<String, dynamic>? ?? const {}),
      profile: json['profile'] as Map<String, dynamic>?,
      consents: json['consents'] == null ? const [] : (json['consents'] as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
      scans: json['scans'] == null ? const [] : (json['scans'] as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
      garments: json['garments'] == null ? const [] : (json['garments'] as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
      outfits: json['outfits'] == null ? const [] : (json['outfits'] as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
      feedback: json['feedback'] == null ? const [] : (json['feedback'] as List<dynamic>).map((e) => Map<String, dynamic>.from(e as Map)).toList(),
    );
  }
}

class DeepGarmentResult {
  final String garmentId;
  final String garmentType;
  final String culturalCategory;
  final List<ColorItem> colors;
  final String pattern;
  final String style;
  final String formality;
  final String season;
  final FabricAnalysis fabric;
  final Map<String, dynamic>? labelData;
  final QualityAssessment quality;
  final CareGuidance careGuidance;
  final List<double>? segmentationBbox;
  final String? segmentationMaskUrl;
  final String provider;
  final bool? isEstimated;

  const DeepGarmentResult({
    required this.garmentId,
    required this.garmentType,
    required this.culturalCategory,
    required this.colors,
    required this.pattern,
    required this.style,
    required this.formality,
    required this.season,
    required this.fabric,
    this.labelData,
    required this.quality,
    required this.careGuidance,
    this.segmentationBbox,
    this.segmentationMaskUrl,
    required this.provider,
    this.isEstimated,
  });

  factory DeepGarmentResult.fromJson(Map<String, dynamic> json) {
    return DeepGarmentResult(
      garmentId: json['garment_id'] as String,
      garmentType: json['garment_type'] as String,
      culturalCategory: json['cultural_category'] as String,
      colors: json['colors'] == null ? const [] : (json['colors'] as List<dynamic>).map((e) => ColorItem.fromJson(e as Map<String, dynamic>)).toList(),
      pattern: json['pattern'] as String,
      style: json['style'] as String,
      formality: json['formality'] as String,
      season: json['season'] as String,
      fabric: FabricAnalysis.fromJson(json['fabric'] as Map<String, dynamic>),
      labelData: json['label_data'] as Map<String, dynamic>?,
      quality: QualityAssessment.fromJson(json['quality'] as Map<String, dynamic>),
      careGuidance: CareGuidance.fromJson(json['care_guidance'] as Map<String, dynamic>),
      segmentationBbox: json['segmentation_bbox'] == null ? null : (json['segmentation_bbox'] as List<dynamic>).map((e) => (e as num).toDouble()).toList(),
      segmentationMaskUrl: json['segmentation_mask_url'] as String?,
      provider: json['provider'] as String,
      isEstimated: json['is_estimated'] as bool?,
    );
  }
}

class DeleteAccountResponse {
  final bool deleted;
  final String userId;
  final int purgedStorageObjects;
  final String purgedAt;

  const DeleteAccountResponse({
    required this.deleted,
    required this.userId,
    required this.purgedStorageObjects,
    required this.purgedAt,
  });

  factory DeleteAccountResponse.fromJson(Map<String, dynamic> json) {
    return DeleteAccountResponse(
      deleted: json['deleted'] as bool,
      userId: json['user_id'] as String,
      purgedStorageObjects: (json['purged_storage_objects'] as num).toInt(),
      purgedAt: json['purged_at'] as String,
    );
  }
}

class DevTokenRequest {
  final String? email;
  final String? displayName;

  const DevTokenRequest({
    this.email,
    this.displayName,
  });

  factory DevTokenRequest.fromJson(Map<String, dynamic> json) {
    return DevTokenRequest(
      email: json['email'] as String?,
      displayName: json['display_name'] as String?,
    );
  }
}

class FabricAnalysis {
  final String primaryFabric;
  final List<FabricBlendItem> blend;
  final String textureNotes;
  final double confidence;
  final String confidenceBand;
  final bool? ocrFused;
  final bool? isEstimated;
  final String? disclaimer;

  const FabricAnalysis({
    required this.primaryFabric,
    required this.blend,
    required this.textureNotes,
    required this.confidence,
    required this.confidenceBand,
    this.ocrFused,
    this.isEstimated,
    this.disclaimer,
  });

  factory FabricAnalysis.fromJson(Map<String, dynamic> json) {
    return FabricAnalysis(
      primaryFabric: json['primary_fabric'] as String,
      blend: json['blend'] == null ? const [] : (json['blend'] as List<dynamic>).map((e) => FabricBlendItem.fromJson(e as Map<String, dynamic>)).toList(),
      textureNotes: json['texture_notes'] as String,
      confidence: (json['confidence'] as num).toDouble(),
      confidenceBand: json['confidence_band'] as String,
      ocrFused: json['ocr_fused'] as bool?,
      isEstimated: json['is_estimated'] as bool?,
      disclaimer: json['disclaimer'] as String?,
    );
  }
}

class FabricBlendItem {
  final String material;
  final int percentage;
  final String? source;

  const FabricBlendItem({
    required this.material,
    required this.percentage,
    this.source,
  });

  factory FabricBlendItem.fromJson(Map<String, dynamic> json) {
    return FabricBlendItem(
      material: json['material'] as String,
      percentage: (json['percentage'] as num).toInt(),
      source: json['source'] as String?,
    );
  }
}

class FastGarmentResult {
  final String garmentType;
  final String culturalCategory;
  final List<ColorItem> colors;
  final String pattern;
  final String style;
  final String formality;
  final String season;
  final String roughFabric;
  final double confidence;
  final String confidenceBand;
  final bool? isEstimated;
  final String? disclaimer;
  final String provider;

  const FastGarmentResult({
    required this.garmentType,
    required this.culturalCategory,
    required this.colors,
    required this.pattern,
    required this.style,
    required this.formality,
    required this.season,
    required this.roughFabric,
    required this.confidence,
    required this.confidenceBand,
    this.isEstimated,
    this.disclaimer,
    required this.provider,
  });

  factory FastGarmentResult.fromJson(Map<String, dynamic> json) {
    return FastGarmentResult(
      garmentType: json['garment_type'] as String,
      culturalCategory: json['cultural_category'] as String,
      colors: json['colors'] == null ? const [] : (json['colors'] as List<dynamic>).map((e) => ColorItem.fromJson(e as Map<String, dynamic>)).toList(),
      pattern: json['pattern'] as String,
      style: json['style'] as String,
      formality: json['formality'] as String,
      season: json['season'] as String,
      roughFabric: json['rough_fabric'] as String,
      confidence: (json['confidence'] as num).toDouble(),
      confidenceBand: json['confidence_band'] as String,
      isEstimated: json['is_estimated'] as bool?,
      disclaimer: json['disclaimer'] as String?,
      provider: json['provider'] as String,
    );
  }
}

class HTTPValidationError {
  final List<ValidationError>? detail;

  const HTTPValidationError({
    this.detail,
  });

  factory HTTPValidationError.fromJson(Map<String, dynamic> json) {
    return HTTPValidationError(
      detail: json['detail'] == null ? null : (json['detail'] as List<dynamic>).map((e) => ValidationError.fromJson(e as Map<String, dynamic>)).toList(),
    );
  }
}

class HealthResponse {
  final String status;
  final String version;
  final String environment;
  final String database;
  final String? redis;
  final String? storage;
  final String? llmProvider;
  final String? taskExecutionMode;

  const HealthResponse({
    required this.status,
    required this.version,
    required this.environment,
    required this.database,
    this.redis,
    this.storage,
    this.llmProvider,
    this.taskExecutionMode,
  });

  factory HealthResponse.fromJson(Map<String, dynamic> json) {
    return HealthResponse(
      status: json['status'] as String,
      version: json['version'] as String,
      environment: json['environment'] as String,
      database: json['database'] as String,
      redis: json['redis'] as String?,
      storage: json['storage'] as String?,
      llmProvider: json['llm_provider'] as String?,
      taskExecutionMode: json['task_execution_mode'] as String?,
    );
  }
}

class LivenessResponse {
  final String status;
  final String version;

  const LivenessResponse({
    required this.status,
    required this.version,
  });

  factory LivenessResponse.fromJson(Map<String, dynamic> json) {
    return LivenessResponse(
      status: json['status'] as String,
      version: json['version'] as String,
    );
  }
}

class LogoutResponse {
  final bool? revoked;

  const LogoutResponse({
    this.revoked,
  });

  factory LogoutResponse.fromJson(Map<String, dynamic> json) {
    return LogoutResponse(
      revoked: json['revoked'] as bool?,
    );
  }
}

class OutfitExplanation {
  final String color;
  final String textureContrast;
  final String silhouetteProportion;
  final String formality;
  final String season;
  final String overallSummary;

  const OutfitExplanation({
    required this.color,
    required this.textureContrast,
    required this.silhouetteProportion,
    required this.formality,
    required this.season,
    required this.overallSummary,
  });

  factory OutfitExplanation.fromJson(Map<String, dynamic> json) {
    return OutfitExplanation(
      color: json['color'] as String,
      textureContrast: json['texture_contrast'] as String,
      silhouetteProportion: json['silhouette_proportion'] as String,
      formality: json['formality'] as String,
      season: json['season'] as String,
      overallSummary: json['overall_summary'] as String,
    );
  }
}

class OutfitFeedbackRequest {
  final String action;
  final String? notes;

  const OutfitFeedbackRequest({
    required this.action,
    this.notes,
  });

  factory OutfitFeedbackRequest.fromJson(Map<String, dynamic> json) {
    return OutfitFeedbackRequest(
      action: json['action'] as String,
      notes: json['notes'] as String?,
    );
  }
}

class OutfitFeedbackResponse {
  final String id;
  final String outfitId;
  final String action;
  final String? notes;
  final String createdAt;

  const OutfitFeedbackResponse({
    required this.id,
    required this.outfitId,
    required this.action,
    this.notes,
    required this.createdAt,
  });

  factory OutfitFeedbackResponse.fromJson(Map<String, dynamic> json) {
    return OutfitFeedbackResponse(
      id: json['id'] as String,
      outfitId: json['outfit_id'] as String,
      action: json['action'] as String,
      notes: json['notes'] as String?,
      createdAt: json['created_at'] as String,
    );
  }
}

class OutfitItemSuggestion {
  final String role;
  final String garmentType;
  final String color;
  final String fabric;
  final String? source;
  final String? garmentId;
  final String? notes;

  const OutfitItemSuggestion({
    required this.role,
    required this.garmentType,
    required this.color,
    required this.fabric,
    this.source,
    this.garmentId,
    this.notes,
  });

  factory OutfitItemSuggestion.fromJson(Map<String, dynamic> json) {
    return OutfitItemSuggestion(
      role: json['role'] as String,
      garmentType: json['garment_type'] as String,
      color: json['color'] as String,
      fabric: json['fabric'] as String,
      source: json['source'] as String?,
      garmentId: json['garment_id'] as String?,
      notes: json['notes'] as String?,
    );
  }
}

class OutfitListResponse {
  final List<OutfitResponse> items;
  final int total;
  final bool? feedbackApplied;

  const OutfitListResponse({
    required this.items,
    required this.total,
    this.feedbackApplied,
  });

  factory OutfitListResponse.fromJson(Map<String, dynamic> json) {
    return OutfitListResponse(
      items: json['items'] == null ? const [] : (json['items'] as List<dynamic>).map((e) => OutfitResponse.fromJson(e as Map<String, dynamic>)).toList(),
      total: (json['total'] as num).toInt(),
      feedbackApplied: json['feedback_applied'] as bool?,
    );
  }
}

class OutfitResponse {
  final String id;
  final String title;
  final double score;
  final double confidence;
  final List<OutfitItemSuggestion> items;
  final OutfitExplanation explanation;
  final Map<String, dynamic>? context;

  const OutfitResponse({
    required this.id,
    required this.title,
    required this.score,
    required this.confidence,
    required this.items,
    required this.explanation,
    this.context,
  });

  factory OutfitResponse.fromJson(Map<String, dynamic> json) {
    return OutfitResponse(
      id: json['id'] as String,
      title: json['title'] as String,
      score: (json['score'] as num).toDouble(),
      confidence: (json['confidence'] as num).toDouble(),
      items: json['items'] == null ? const [] : (json['items'] as List<dynamic>).map((e) => OutfitItemSuggestion.fromJson(e as Map<String, dynamic>)).toList(),
      explanation: OutfitExplanation.fromJson(json['explanation'] as Map<String, dynamic>),
      context: json['context'] as Map<String, dynamic>?,
    );
  }
}

class ProfileResponse {
  final String? displayName;
  final String region;
  final String? climateZone;
  final Map<String, dynamic> stylePrefs;
  final String? undertone;
  final String? bodyShape;
  final String? personalizationNote;

  const ProfileResponse({
    this.displayName,
    required this.region,
    this.climateZone,
    required this.stylePrefs,
    this.undertone,
    this.bodyShape,
    this.personalizationNote,
  });

  factory ProfileResponse.fromJson(Map<String, dynamic> json) {
    return ProfileResponse(
      displayName: json['display_name'] as String?,
      region: json['region'] as String,
      climateZone: json['climate_zone'] as String?,
      stylePrefs: (json['style_prefs'] as Map<String, dynamic>? ?? const {}),
      undertone: json['undertone'] as String?,
      bodyShape: json['body_shape'] as String?,
      personalizationNote: json['personalization_note'] as String?,
    );
  }
}

class ProfileUpdateRequest {
  final String? displayName;
  final String? region;
  final String? climateZone;
  final Map<String, dynamic>? stylePrefs;

  const ProfileUpdateRequest({
    this.displayName,
    this.region,
    this.climateZone,
    this.stylePrefs,
  });

  factory ProfileUpdateRequest.fromJson(Map<String, dynamic> json) {
    return ProfileUpdateRequest(
      displayName: json['display_name'] as String?,
      region: json['region'] as String?,
      climateZone: json['climate_zone'] as String?,
      stylePrefs: json['style_prefs'] as Map<String, dynamic>?,
    );
  }
}

class QualityAssessment {
  final QualityMetric weaveDensity;
  final QualityMetric pilling;
  final QualityMetric stitching;
  final QualityMetric drape;
  final QualityMetric sheen;
  final QualityMetric wrinkleTendency;
  final QualityMetric durability;
  final QualityMetric expectedWashLife;
  final double overallScore;
  final double confidence;
  final String confidenceBand;
  final bool? macroUsed;
  final bool? isEstimated;
  final List<String>? caveats;

  const QualityAssessment({
    required this.weaveDensity,
    required this.pilling,
    required this.stitching,
    required this.drape,
    required this.sheen,
    required this.wrinkleTendency,
    required this.durability,
    required this.expectedWashLife,
    required this.overallScore,
    required this.confidence,
    required this.confidenceBand,
    this.macroUsed,
    this.isEstimated,
    this.caveats,
  });

  factory QualityAssessment.fromJson(Map<String, dynamic> json) {
    return QualityAssessment(
      weaveDensity: QualityMetric.fromJson(json['weave_density'] as Map<String, dynamic>),
      pilling: QualityMetric.fromJson(json['pilling'] as Map<String, dynamic>),
      stitching: QualityMetric.fromJson(json['stitching'] as Map<String, dynamic>),
      drape: QualityMetric.fromJson(json['drape'] as Map<String, dynamic>),
      sheen: QualityMetric.fromJson(json['sheen'] as Map<String, dynamic>),
      wrinkleTendency: QualityMetric.fromJson(json['wrinkle_tendency'] as Map<String, dynamic>),
      durability: QualityMetric.fromJson(json['durability'] as Map<String, dynamic>),
      expectedWashLife: QualityMetric.fromJson(json['expected_wash_life'] as Map<String, dynamic>),
      overallScore: (json['overall_score'] as num).toDouble(),
      confidence: (json['confidence'] as num).toDouble(),
      confidenceBand: json['confidence_band'] as String,
      macroUsed: json['macro_used'] as bool?,
      isEstimated: json['is_estimated'] as bool?,
      caveats: json['caveats'] == null ? null : (json['caveats'] as List<dynamic>).map((e) => e as String).toList(),
    );
  }
}

class QualityMetric {
  final double score;
  final String label;
  final double confidence;
  final String notes;

  const QualityMetric({
    required this.score,
    required this.label,
    required this.confidence,
    required this.notes,
  });

  factory QualityMetric.fromJson(Map<String, dynamic> json) {
    return QualityMetric(
      score: (json['score'] as num).toDouble(),
      label: json['label'] as String,
      confidence: (json['confidence'] as num).toDouble(),
      notes: json['notes'] as String,
    );
  }
}

class SaveToWardrobeRequest {
  final String garmentId;
  final String? wardrobeId;
  final String? notes;

  const SaveToWardrobeRequest({
    required this.garmentId,
    this.wardrobeId,
    this.notes,
  });

  factory SaveToWardrobeRequest.fromJson(Map<String, dynamic> json) {
    return SaveToWardrobeRequest(
      garmentId: json['garment_id'] as String,
      wardrobeId: json['wardrobe_id'] as String?,
      notes: json['notes'] as String?,
    );
  }
}

class ScanImageUrls {
  final String primary;
  final String? macro;
  final String? label;
  final String? segmentationMask;

  const ScanImageUrls({
    required this.primary,
    this.macro,
    this.label,
    this.segmentationMask,
  });

  factory ScanImageUrls.fromJson(Map<String, dynamic> json) {
    return ScanImageUrls(
      primary: json['primary'] as String,
      macro: json['macro'] as String?,
      label: json['label'] as String?,
      segmentationMask: json['segmentation_mask'] as String?,
    );
  }
}

class ScanListResponse {
  final List<ScanResponse> items;
  final int total;

  const ScanListResponse({
    required this.items,
    required this.total,
  });

  factory ScanListResponse.fromJson(Map<String, dynamic> json) {
    return ScanListResponse(
      items: json['items'] == null ? const [] : (json['items'] as List<dynamic>).map((e) => ScanResponse.fromJson(e as Map<String, dynamic>)).toList(),
      total: (json['total'] as num).toInt(),
    );
  }
}

class ScanResponse {
  final String scanId;
  final String? garmentId;
  final String status;
  final bool? idempotentReplay;
  final bool? exifStripped;
  final ScanImageUrls imageUrls;
  final Map<String, dynamic>? context;
  final Map<String, dynamic>? timingsMs;
  final FastGarmentResult? fastResult;
  final DeepGarmentResult? deepResult;
  final List<OutfitResponse>? outfits;
  final String? errorMessage;
  final String createdAt;
  final String updatedAt;

  const ScanResponse({
    required this.scanId,
    this.garmentId,
    required this.status,
    this.idempotentReplay,
    this.exifStripped,
    required this.imageUrls,
    this.context,
    this.timingsMs,
    this.fastResult,
    this.deepResult,
    this.outfits,
    this.errorMessage,
    required this.createdAt,
    required this.updatedAt,
  });

  factory ScanResponse.fromJson(Map<String, dynamic> json) {
    return ScanResponse(
      scanId: json['scan_id'] as String,
      garmentId: json['garment_id'] as String?,
      status: json['status'] as String,
      idempotentReplay: json['idempotent_replay'] as bool?,
      exifStripped: json['exif_stripped'] as bool?,
      imageUrls: ScanImageUrls.fromJson(json['image_urls'] as Map<String, dynamic>),
      context: json['context'] as Map<String, dynamic>?,
      timingsMs: json['timings_ms'] as Map<String, dynamic>?,
      fastResult: json['fast_result'] == null ? null : FastGarmentResult.fromJson(json['fast_result'] as Map<String, dynamic>),
      deepResult: json['deep_result'] == null ? null : DeepGarmentResult.fromJson(json['deep_result'] as Map<String, dynamic>),
      outfits: json['outfits'] == null ? null : (json['outfits'] as List<dynamic>).map((e) => OutfitResponse.fromJson(e as Map<String, dynamic>)).toList(),
      errorMessage: json['error_message'] as String?,
      createdAt: json['created_at'] as String,
      updatedAt: json['updated_at'] as String,
    );
  }
}

class SessionRequest {
  final String? accessToken;

  const SessionRequest({
    this.accessToken,
  });

  factory SessionRequest.fromJson(Map<String, dynamic> json) {
    return SessionRequest(
      accessToken: json['access_token'] as String?,
    );
  }
}

class SessionResponse {
  final bool? authenticated;
  final String userId;
  final String authProvider;

  const SessionResponse({
    this.authenticated,
    required this.userId,
    required this.authProvider,
  });

  factory SessionResponse.fromJson(Map<String, dynamic> json) {
    return SessionResponse(
      authenticated: json['authenticated'] as bool?,
      userId: json['user_id'] as String,
      authProvider: json['auth_provider'] as String,
    );
  }
}

class TokenResponse {
  final String accessToken;
  final String? tokenType;
  final String userId;
  final String authProvider;

  const TokenResponse({
    required this.accessToken,
    this.tokenType,
    required this.userId,
    required this.authProvider,
  });

  factory TokenResponse.fromJson(Map<String, dynamic> json) {
    return TokenResponse(
      accessToken: json['access_token'] as String,
      tokenType: json['token_type'] as String?,
      userId: json['user_id'] as String,
      authProvider: json['auth_provider'] as String,
    );
  }
}

class UserMeResponse {
  final String userId;
  final String? email;
  final String authProvider;
  final ProfileResponse profile;
  final ConsentResponse? latestConsent;

  const UserMeResponse({
    required this.userId,
    this.email,
    required this.authProvider,
    required this.profile,
    this.latestConsent,
  });

  factory UserMeResponse.fromJson(Map<String, dynamic> json) {
    return UserMeResponse(
      userId: json['user_id'] as String,
      email: json['email'] as String?,
      authProvider: json['auth_provider'] as String,
      profile: ProfileResponse.fromJson(json['profile'] as Map<String, dynamic>),
      latestConsent: json['latest_consent'] == null ? null : ConsentResponse.fromJson(json['latest_consent'] as Map<String, dynamic>),
    );
  }
}

class ValidationError {
  final List<dynamic> loc;
  final String msg;
  final String type;
  final dynamic input;
  final Map<String, dynamic>? ctx;

  const ValidationError({
    required this.loc,
    required this.msg,
    required this.type,
    this.input,
    this.ctx,
  });

  factory ValidationError.fromJson(Map<String, dynamic> json) {
    return ValidationError(
      loc: (json['loc'] as List<dynamic>? ?? const []),
      msg: json['msg'] as String,
      type: json['type'] as String,
      input: json['input'],
      ctx: json['ctx'] as Map<String, dynamic>?,
    );
  }
}

class WardrobeGarmentListResponse {
  final List<WardrobeGarmentResponse> items;
  final int total;

  const WardrobeGarmentListResponse({
    required this.items,
    required this.total,
  });

  factory WardrobeGarmentListResponse.fromJson(Map<String, dynamic> json) {
    return WardrobeGarmentListResponse(
      items: json['items'] == null ? const [] : (json['items'] as List<dynamic>).map((e) => WardrobeGarmentResponse.fromJson(e as Map<String, dynamic>)).toList(),
      total: (json['total'] as num).toInt(),
    );
  }
}

class WardrobeGarmentResponse {
  final String id;
  final String? wardrobeId;
  final String? scanId;
  final bool isInWardrobe;
  final String garmentType;
  final String culturalCategory;
  final List<ColorItem> colors;
  final String pattern;
  final String style;
  final String formality;
  final String season;
  final String primaryFabric;
  final double fabricConfidence;
  final double qualityOverallScore;
  final double qualityConfidence;
  final Map<String, dynamic>? careGuidance;
  final Map<String, dynamic>? imageUrls;
  final String? notes;
  final bool? isEstimated;
  final String createdAt;

  const WardrobeGarmentResponse({
    required this.id,
    this.wardrobeId,
    this.scanId,
    required this.isInWardrobe,
    required this.garmentType,
    required this.culturalCategory,
    required this.colors,
    required this.pattern,
    required this.style,
    required this.formality,
    required this.season,
    required this.primaryFabric,
    required this.fabricConfidence,
    required this.qualityOverallScore,
    required this.qualityConfidence,
    this.careGuidance,
    this.imageUrls,
    this.notes,
    this.isEstimated,
    required this.createdAt,
  });

  factory WardrobeGarmentResponse.fromJson(Map<String, dynamic> json) {
    return WardrobeGarmentResponse(
      id: json['id'] as String,
      wardrobeId: json['wardrobe_id'] as String?,
      scanId: json['scan_id'] as String?,
      isInWardrobe: json['is_in_wardrobe'] as bool,
      garmentType: json['garment_type'] as String,
      culturalCategory: json['cultural_category'] as String,
      colors: json['colors'] == null ? const [] : (json['colors'] as List<dynamic>).map((e) => ColorItem.fromJson(e as Map<String, dynamic>)).toList(),
      pattern: json['pattern'] as String,
      style: json['style'] as String,
      formality: json['formality'] as String,
      season: json['season'] as String,
      primaryFabric: json['primary_fabric'] as String,
      fabricConfidence: (json['fabric_confidence'] as num).toDouble(),
      qualityOverallScore: (json['quality_overall_score'] as num).toDouble(),
      qualityConfidence: (json['quality_confidence'] as num).toDouble(),
      careGuidance: json['care_guidance'] as Map<String, dynamic>?,
      imageUrls: json['image_urls'] as Map<String, dynamic>?,
      notes: json['notes'] as String?,
      isEstimated: json['is_estimated'] as bool?,
      createdAt: json['created_at'] as String,
    );
  }
}

class WardrobeGarmentUpdateRequest {
  final String? garmentType;
  final String? culturalCategory;
  final String? pattern;
  final String? style;
  final String? formality;
  final String? season;
  final String? primaryFabric;
  final String? notes;

  const WardrobeGarmentUpdateRequest({
    this.garmentType,
    this.culturalCategory,
    this.pattern,
    this.style,
    this.formality,
    this.season,
    this.primaryFabric,
    this.notes,
  });

  factory WardrobeGarmentUpdateRequest.fromJson(Map<String, dynamic> json) {
    return WardrobeGarmentUpdateRequest(
      garmentType: json['garment_type'] as String?,
      culturalCategory: json['cultural_category'] as String?,
      pattern: json['pattern'] as String?,
      style: json['style'] as String?,
      formality: json['formality'] as String?,
      season: json['season'] as String?,
      primaryFabric: json['primary_fabric'] as String?,
      notes: json['notes'] as String?,
    );
  }
}

class WardrobeOutfitsRequest {
  final String? anchorGarmentId;
  final String? occasion;
  final String? season;
  final String? weather;
  final int? limit;

  const WardrobeOutfitsRequest({
    this.anchorGarmentId,
    this.occasion,
    this.season,
    this.weather,
    this.limit,
  });

  factory WardrobeOutfitsRequest.fromJson(Map<String, dynamic> json) {
    return WardrobeOutfitsRequest(
      anchorGarmentId: json['anchor_garment_id'] as String?,
      occasion: json['occasion'] as String?,
      season: json['season'] as String?,
      weather: json['weather'] as String?,
      limit: (json['limit'] as num?)?.toInt(),
    );
  }
}

class WardrobeResponse {
  final String id;
  final String name;
  final bool isDefault;
  final int? garmentCount;
  final String createdAt;

  const WardrobeResponse({
    required this.id,
    required this.name,
    required this.isDefault,
    this.garmentCount,
    required this.createdAt,
  });

  factory WardrobeResponse.fromJson(Map<String, dynamic> json) {
    return WardrobeResponse(
      id: json['id'] as String,
      name: json['name'] as String,
      isDefault: json['is_default'] as bool,
      garmentCount: (json['garment_count'] as num?)?.toInt(),
      createdAt: json['created_at'] as String,
    );
  }
}

class WsTicketRequest {
  final String scanId;

  const WsTicketRequest({
    required this.scanId,
  });

  factory WsTicketRequest.fromJson(Map<String, dynamic> json) {
    return WsTicketRequest(
      scanId: json['scan_id'] as String,
    );
  }
}

class WsTicketResponse {
  final String ticket;
  final int expiresIn;

  const WsTicketResponse({
    required this.ticket,
    required this.expiresIn,
  });

  factory WsTicketResponse.fromJson(Map<String, dynamic> json) {
    return WsTicketResponse(
      ticket: json['ticket'] as String,
      expiresIn: (json['expires_in'] as num).toInt(),
    );
  }
}
