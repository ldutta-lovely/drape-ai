// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ScanResponse, WardrobeGarmentResponse } from '../types/api';
import { ClosetAnalyticsStrip, computeClosetSummary } from './ClosetAnalyticsStrip';
import { RadarChart } from './RadarChart';
import { ScanResultsView } from './ScanResultsView';

describe('Atelier frontend features (RadarChart, ClosetAnalyticsStrip, ScanResultsView)', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders interactive RadarChart with confidence-aware blur and vertex selection', () => {
    const { container } = render(
      <RadarChart
        title="8-Axis Textile Fingerprint"
        overallConfidence={0.55}
        axes={[
          { key: 'weave', label: 'Weave Density', shortLabel: 'Weave', value: 4.2, detail: 'Balanced tight plain weave' },
          { key: 'drape', label: 'Natural Drape', shortLabel: 'Drape', value: 4.5, detail: 'Fluid natural fall' },
          { key: 'sheen', label: 'Surface Sheen', shortLabel: 'Sheen', value: 3.1, detail: 'Matte organic luster' },
          { key: 'durability', label: 'Durability', shortLabel: 'Durability', value: 4.0, detail: 'Everyday resilient' },
        ]}
      />,
    );

    expect(screen.getByRole('img', { name: /8-Axis Textile Fingerprint/i })).toBeTruthy();
    expect(screen.getByText('Confidence 55%')).toBeTruthy();
    expect(container.querySelector('feGaussianBlur')).not.toBeNull();

    const drapeDot = screen.getByRole('button', { name: /Natural Drape: 4\.5 out of 5/i });
    fireEvent.click(drapeDot);
    expect(screen.getByText('Fluid natural fall')).toBeTruthy();
  });

  it('computes ClosetAnalyticsStrip textile mix, color wheel, and capsule gap hints', () => {
    const garments: WardrobeGarmentResponse[] = [
      {
        id: 'g-1',
        wardrobe_id: 'w-1',
        scan_id: 's-1',
        is_in_wardrobe: true,
        garment_type: 'kurta',
        cultural_category: 'south_asian',
        colors: [{ name: 'Indigo', hex: '#20366E', role: 'primary', confidence: 0.9 }],
        pattern: 'solid',
        style: 'casual',
        formality: 'smart_casual',
        season: 'summer',
        primary_fabric: 'khadi',
        fabric_confidence: 0.85,
        quality_overall_score: 4.2,
        quality_confidence: 0.8,
        care_guidance: { washing: 'Cold hand wash' },
        image_urls: { primary: null },
        notes: null,
        is_estimated: true,
        created_at: '2026-12-08T00:00:00Z',
      },
      {
        id: 'g-2',
        wardrobe_id: 'w-1',
        scan_id: 's-2',
        is_in_wardrobe: true,
        garment_type: 'shirt',
        cultural_category: 'global',
        colors: [{ name: 'Ivory', hex: '#F4EFE6', role: 'primary', confidence: 0.9 }],
        pattern: 'solid',
        style: 'casual',
        formality: 'casual',
        season: 'summer',
        primary_fabric: 'linen',
        fabric_confidence: 0.88,
        quality_overall_score: 4.0,
        quality_confidence: 0.82,
        care_guidance: { washing: 'Gentle cycle' },
        image_urls: { primary: null },
        notes: null,
        is_estimated: true,
        created_at: '2026-12-08T00:00:00Z',
      },
    ];

    const summary = computeClosetSummary(garments);
    expect(summary.total).toBe(2);
    expect(summary.avgQuality).toBeCloseTo(4.1, 2);
    expect(summary.capsuleHint).toContain('no bottomwear yet');

    const onFilter = vi.fn();
    render(<ClosetAnalyticsStrip garments={garments} onFilterTerm={onFilter} />);

    expect(screen.getByText('Avg quality 4.1/5.0 (est.)')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Indigo/i }));
    expect(onFilter).toHaveBeenCalledWith('Indigo');
  });

  it('renders segmentation wipe controls and 8-axis radar inside ScanResultsView', () => {
    const metric = (score: number, label: string) => ({
      score,
      label,
      confidence: 0.85,
      notes: 'Clear visual signal.',
    });

    const scan: ScanResponse = {
      scan_id: 'scan-1',
      garment_id: 'g-1',
      status: 'completed',
      idempotent_replay: false,
      exif_stripped: true,
      image_urls: {
        primary: '/v1/media/signed/primary.jpg?expires=1&sig=a',
        macro: null,
        label: null,
        segmentation_mask: '/v1/media/signed/mask.png?expires=1&sig=b',
      },
      context: { occasion: 'smart_casual' },
      timings_ms: { total_fast_response: 180 },
      fast_result: {
        garment_type: 'kurta',
        cultural_category: 'south_asian',
        colors: [{ name: 'Indigo', hex: '#20366E', role: 'primary', confidence: 0.9 }],
        pattern: 'solid',
        style: 'artisanal',
        formality: 'smart_casual',
        season: 'summer',
        rough_fabric: 'khadi',
        confidence: 0.86,
        confidence_band: 'high',
        is_estimated: true,
        disclaimer: 'Estimated AI garment attributes.',
        provider: 'mock',
      },
      deep_result: {
        garment_id: 'g-1',
        garment_type: 'kurta',
        cultural_category: 'south_asian',
        colors: [{ name: 'Indigo', hex: '#20366E', role: 'primary', confidence: 0.9 }],
        pattern: 'solid',
        style: 'artisanal',
        formality: 'smart_casual',
        season: 'summer',
        fabric: {
          primary_fabric: 'khadi',
          blend: [{ material: 'cotton', percentage: 100, source: 'visual_estimate' }],
          texture_notes: 'Handspun slub texture.',
          confidence: 0.84,
          confidence_band: 'high',
          ocr_fused: false,
          is_estimated: true,
          disclaimer: 'Estimated textile composition.',
        },
        label_data: null,
        quality: {
          weave_density: metric(4.2, 'Dense weave'),
          pilling: metric(4.1, 'Low pilling'),
          stitching: metric(4.0, 'Clean seams'),
          drape: metric(4.3, 'Fluid fall'),
          sheen: metric(3.4, 'Matte sheen'),
          wrinkle_tendency: metric(3.5, 'Moderate crease'),
          durability: metric(4.1, 'Resilient'),
          expected_wash_life: metric(4.0, '50+ cycles'),
          overall_score: 4.1,
          confidence: 0.82,
          confidence_band: 'high',
          macro_used: false,
          is_estimated: true,
          caveats: [],
        },
        care_guidance: {
          washing: 'Cold hand wash',
          drying: 'Line dry in shade',
          ironing: 'Medium steam',
          storage: 'Fold on shelf',
          special_warnings: [],
          fabric_basis: 'khadi',
        },
        segmentation_bbox: [10, 10, 200, 200],
        segmentation_mask_url: '/v1/media/signed/mask.png?expires=1&sig=b',
        provider: 'mock',
        is_estimated: true,
      },
      outfits: [],
      error_message: null,
      created_at: '2026-12-08T00:00:00Z',
      updated_at: '2026-12-08T00:00:00Z',
    };

    render(
      <ScanResultsView
        scan={scan}
        isSavedToWardrobe={false}
        isSavingWardrobe={false}
        onSaveToWardrobe={async () => {}}
        onDeleteScan={async () => {}}
        onOutfitFeedback={async () => {}}
      />,
    );

    expect(screen.getByLabelText('Foreground isolation swatch check')).toBeTruthy();
    const slider = screen.getByLabelText('Segmentation mask wipe percentage') as HTMLInputElement;
    fireEvent.change(slider, { target: { value: '75' } });
    expect(screen.getByText('75%')).toBeTruthy();
    expect(screen.getByRole('img', { name: /8-Axis Textile Fingerprint/i })).toBeTruthy();
  });
});
