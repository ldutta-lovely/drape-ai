import { describe, expect, it } from 'vitest';
import { DrapeApiError, resolveMediaUrl } from './api';
import { formatBytes, formatConfidencePct, getConfidenceBand, labelize } from './format';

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

