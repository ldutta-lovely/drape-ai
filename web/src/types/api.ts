/**
 * Typed contracts matching FastAPI Pydantic v2 schemas in /backend/app/schemas/*.
 */

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id: string | null;
  };
}

export interface HealthResponse {
  status: string;
  version: string;
  environment: string;
  database: string;
  redis?: string;
  storage: string | null;
  llm_provider: string | null;
  task_execution_mode: string | null;
}

export interface DevTokenRequest {
  email: string;
  display_name: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user_id: string;
  auth_provider: string;
}

export interface AuthenticatedUserResponse {
  user_id: string;
  email: string | null;
  auth_provider: string;
  has_essential_consent: boolean;
  ml_training_opt_in: boolean;
  analytics_opt_in: boolean;
}

export interface WsTicketResponse {
  ticket: string;
  expires_in: number;
}

export interface SessionResponse {
  authenticated: boolean;
  user_id: string;
  auth_provider: string;
}

export interface LogoutResponse {
  revoked: boolean;
}

export interface AuthProvidersResponse {
  auth_provider: 'dev' | 'supabase' | 'firebase' | string;
  dev_auth_enabled: boolean;
  supabase_url: string | null;
  supabase_anon_key: string | null;
  firebase_project_id: string | null;
  firebase_api_key: string | null;
}

export interface ConsentRequest {
  policy_version: string;
  essential_processing: boolean;
  ml_training_opt_in: boolean;
  analytics_opt_in: boolean;
}

export interface ConsentResponse {
  id: string;
  policy_version: string;
  essential_processing: boolean;
  ml_training_opt_in: boolean;
  analytics_opt_in: boolean;
  consented_at: string;
}

export interface ProfileUpdateRequest {
  display_name?: string | null;
  region?: string | null;
  climate_zone?: string | null;
  style_prefs?: Record<string, unknown> | null;
}

export interface ProfileResponse {
  display_name: string | null;
  region: string;
  climate_zone: string | null;
  style_prefs: Record<string, unknown>;
  undertone: string | null;
  body_shape: string | null;
  personalization_note: string;
}

export interface UserMeResponse {
  user_id: string;
  email: string | null;
  auth_provider: string;
  profile: ProfileResponse;
  latest_consent: ConsentResponse | null;
}

export interface DataExportResponse {
  exported_at: string;
  user: Record<string, unknown>;
  profile: Record<string, unknown> | null;
  consents: Array<Record<string, unknown>>;
  scans: Array<Record<string, unknown>>;
  garments: Array<Record<string, unknown>>;
  outfits: Array<Record<string, unknown>>;
  feedback: Array<Record<string, unknown>>;
}

export interface DeleteAccountResponse {
  deleted: boolean;
  user_id: string;
  purged_storage_objects: number;
  purged_at: string;
}

export interface ColorItem {
  name: string;
  hex: string;
  role: string;
  confidence: number;
}

export interface FastGarmentResult {
  garment_type: string;
  cultural_category: string;
  colors: ColorItem[];
  pattern: string;
  style: string;
  formality: string;
  season: string;
  rough_fabric: string;
  confidence: number;
  confidence_band: string;
  is_estimated: boolean;
  disclaimer: string;
  provider: string;
}

export interface FabricBlendItem {
  material: string;
  percentage: number;
  source: string;
}

export interface FabricAnalysis {
  primary_fabric: string;
  blend: FabricBlendItem[];
  texture_notes: string;
  confidence: number;
  confidence_band: string;
  ocr_fused: boolean;
  is_estimated: boolean;
  disclaimer: string;
}

export interface QualityMetric {
  score: number;
  label: string;
  confidence: number;
  notes: string;
}

export interface QualityAssessment {
  weave_density: QualityMetric;
  pilling: QualityMetric;
  stitching: QualityMetric;
  drape: QualityMetric;
  sheen: QualityMetric;
  wrinkle_tendency: QualityMetric;
  durability: QualityMetric;
  expected_wash_life: QualityMetric;
  overall_score: number;
  confidence: number;
  confidence_band: string;
  macro_used: boolean;
  is_estimated: boolean;
  caveats: string[];
}

export interface CareGuidance {
  washing: string;
  drying: string;
  ironing: string;
  storage: string;
  special_warnings: string[];
  fabric_basis: string;
}

export interface DeepGarmentResult {
  garment_id: string;
  garment_type: string;
  cultural_category: string;
  colors: ColorItem[];
  pattern: string;
  style: string;
  formality: string;
  season: string;
  fabric: FabricAnalysis;
  label_data: Record<string, unknown> | null;
  quality: QualityAssessment;
  care_guidance: CareGuidance;
  segmentation_bbox: number[];
  segmentation_mask_url: string | null;
  provider: string;
  is_estimated: boolean;
}

export interface OutfitItemSuggestion {
  role: string;
  garment_type: string;
  color: string;
  fabric: string;
  source: 'catalog' | 'wardrobe';
  garment_id: string | null;
  notes: string;
}

export interface OutfitExplanation {
  color: string;
  texture_contrast: string;
  silhouette_proportion: string;
  formality: string;
  season: string;
  overall_summary: string;
}

export interface OutfitResponse {
  id: string;
  title: string;
  score: number;
  confidence: number;
  items: OutfitItemSuggestion[];
  explanation: OutfitExplanation;
  context: Record<string, string>;
}

export type FeedbackAction = 'like' | 'dislike' | 'save' | 'wear';

export interface OutfitFeedbackRequest {
  action: FeedbackAction;
  notes?: string | null;
}

export interface OutfitFeedbackResponse {
  id: string;
  outfit_id: string;
  action: string;
  notes: string | null;
  created_at: string;
}

export interface WardrobeOutfitsRequest {
  anchor_garment_id?: string | null;
  occasion?: string | null;
  season?: string | null;
  weather?: string | null;
  limit?: number;
}

export interface BuildOutfitRequest {
  garment_ids: string[];
  title?: string | null;
  occasion?: string | null;
  season?: string | null;
  weather?: string | null;
}

export interface OutfitListResponse {
  items: OutfitResponse[];
  total: number;
  feedback_applied: boolean;
}

export interface ScanImageUrls {
  primary: string;
  macro: string | null;
  label: string | null;
  segmentation_mask: string | null;
}

export type ScanStatus = 'pending' | 'fast_complete' | 'deep_running' | 'completed' | 'failed';

export interface InputQualityReport {
  passed: boolean;
  status: 'pass' | 'warn' | 'reject';
  width: number;
  height: number;
  blur_score: number;
  mean_brightness: number;
  foreground_ratio: number;
  texture_std: number;
  ood_score: number | null;
  issues: string[];
  recommendations: string[];
  confidence_multiplier: number;
}

export interface ScanResponse {
  scan_id: string;
  garment_id: string | null;
  status: ScanStatus;
  idempotent_replay: boolean;
  exif_stripped: boolean;
  image_urls: ScanImageUrls;
  context: Record<string, unknown>;
  timings_ms: Record<string, unknown>;
  fast_result: FastGarmentResult | null;
  deep_result: DeepGarmentResult | null;
  outfits: OutfitResponse[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScanListResponse {
  items: ScanResponse[];
  total: number;
}

export interface WardrobeResponse {
  id: string;
  name: string;
  is_default: boolean;
  garment_count: number;
  created_at: string;
}

export interface SaveToWardrobeRequest {
  garment_id: string;
  wardrobe_id?: string | null;
  notes?: string | null;
}

export interface WardrobeGarmentUpdateRequest {
  garment_type?: string | null;
  cultural_category?: string | null;
  pattern?: string | null;
  style?: string | null;
  formality?: string | null;
  season?: string | null;
  primary_fabric?: string | null;
  notes?: string | null;
}

export interface WardrobeGarmentResponse {
  id: string;
  wardrobe_id: string | null;
  scan_id: string | null;
  is_in_wardrobe: boolean;
  garment_type: string;
  cultural_category: string;
  colors: ColorItem[];
  pattern: string;
  style: string;
  formality: string;
  season: string;
  primary_fabric: string;
  fabric_confidence: number;
  quality_overall_score: number;
  quality_confidence: number;
  care_guidance: Partial<CareGuidance>;
  image_urls: Record<string, string | null>;
  notes: string | null;
  is_estimated: boolean;
  created_at: string;
}

export interface WardrobeGarmentListResponse {
  items: WardrobeGarmentResponse[];
  total: number;
}
