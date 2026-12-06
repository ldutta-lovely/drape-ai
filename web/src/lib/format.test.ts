import { describe, expect, it } from 'vitest';
import { DrapeApiError, resolveMediaUrl } from './api';
import {
  formatBytes,
  formatConfidencePct,
  formatInputQualityIssue,
  getConfidenceBand,
  labelize,
  parseInputQuality,
} from './format';

describe('format helpers', () => {
  it('formats snake_case labels cleanly', () => {
    expect(labelize('south_asian')).toBe('South Asian');
    expect(labelize('smart_casual')).toBe('Smart Casual');
    expect(labelize(null)).toBe('—');
  });

  it('computes confidence percentages and bands accurately', () => {
    expect(formatConfidencePct(0.843)).toBe(84);
    expect(formatConfidencePct(1.5)).toBe(100);
    expect(formatConfidencePct(-0.2)).toBe(0);

    expect(getConfidenceBand(0.85)).toBe('high');
    expect(getConfidenceBand(0.65)).toBe('medium');
    expect(getConfidenceBand(0.45)).toBe('low');
    expect(getConfidenceBand(0.95, 'low')).toBe('low');
  });

  it('formats byte sizes cleanly', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2 KB');
    expect(formatBytes(2 * 1024 * 1024)).toBe('2.0 MB');
  });
});

describe('api helpers', () => {
  it('resolves relative signed storage paths and absolute URLs', () => {
    expect(resolveMediaUrl(null)).toBeNull();
    expect(resolveMediaUrl('https://cdn.example.com/a.jpg')).toBe('https://cdn.example.com/a.jpg');
    expect(resolveMediaUrl('/v1/media/signed/users/1/primary.jpg?sig=abc')).toBe(
      '/v1/media/signed/users/1/primary.jpg?sig=abc',
    );
  });

  it('preserves structured DrapeApiError metadata', () => {
    const err = new DrapeApiError('Consent needed', 403, 'CONSENT_REQUIRED', 'req_123');
    expect(err.status).toBe(403);
    expect(err.code).toBe('CONSENT_REQUIRED');
    expect(err.requestId).toBe('req_123');
    expect(err.message).toBe('Consent needed');
  });
});

describe('input quality helpers', () => {
  it('parses structured input_quality metadata safely from scan.context', () => {
    expect(parseInputQuality(null)).toBeNull();
    expect(parseInputQuality({})).toBeNull();
    expect(parseInputQuality({ input_quality: { status: 'invalid' } })).toBeNull();

    const parsed = parseInputQuality({
      input_quality: {
        passed: false,
        status: 'reject',
        width: 240,
        height: 320,
        blur_score: 4.5,
        mean_brightness: 22.0,
        foreground_ratio: 0.38,
        texture_std: 1.8,
        ood_score: null,
        issues: ['synthetic_or_blank', 'underexposed'],
        recommendations: ['Move near indirect daylight.'],
        confidence_multiplier: 0.63,
      },
    });
    expect(parsed).not.toBeNull();
    expect(parsed?.status).toBe('reject');
    expect(parsed?.passed).toBe(false);
    expect(parsed?.blur_score).toBe(4.5);
    expect(parsed?.confidence_multiplier).toBe(0.63);
    expect(parsed?.recommendations).toEqual(['Move near indirect daylight.']);
  });

  it('formats machine quality issue codes for UI chips', () => {
    expect(formatInputQualityIssue('synthetic_or_blank')).toBe('Low Surface Detail');
    expect(formatInputQualityIssue('slightly_blurry')).toBe('Slightly Soft Focus');
    expect(formatInputQualityIssue('out_of_domain')).toBe('Non-Garment / OOD');
    expect(formatInputQualityIssue('custom_flag')).toBe('Custom Flag');
  });
});

