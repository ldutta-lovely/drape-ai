import type {
  ApiErrorEnvelope,
  AuthenticatedUserResponse,
  AuthProvidersResponse,
  BuildOutfitRequest,
  ConsentRequest,
  ConsentResponse,
  DataExportResponse,
  DeleteAccountResponse,
  DevTokenRequest,
  FeedbackAction,
  HealthResponse,
  LogoutResponse,
  OutfitFeedbackResponse,
  OutfitListResponse,
  OutfitResponse,
  ProfileResponse,
  ProfileUpdateRequest,
  SaveToWardrobeRequest,
  ScanListResponse,
  ScanResponse,
  SessionResponse,
  TokenResponse,
  UserMeResponse,
  WardrobeGarmentListResponse,
  WardrobeGarmentResponse,
  WardrobeGarmentUpdateRequest,
  WardrobeOutfitsRequest,
  WardrobeResponse,
  WsTicketResponse,
} from '../types/api';
import { COOKIE_SESSION_SENTINEL, loadStoredApiOrigin } from './storage';

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export class DrapeApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;

  constructor(message: string, status: number, code = 'API_ERROR', requestId: string | null = null) {
    super(message);
    this.name = 'DrapeApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export function getApiBasePrefix(): string {
  const origin = loadStoredApiOrigin().replace(/\/+$/, '');
  return origin ? `${origin}/v1` : '/v1';
}

export function resolveMediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  if (
    url.startsWith('http://') ||
    url.startsWith('https://') ||
    url.startsWith('blob:') ||
    url.startsWith('data:')
  ) {
    return url;
  }
  const origin = loadStoredApiOrigin().replace(/\/+$/, '');
  return origin ? `${origin}${url}` : url;
}

async function parseErrorResponse(res: Response): Promise<DrapeApiError> {
  let text = '';
  try {
    text = await res.text();
    const parsed = JSON.parse(text) as Partial<ApiErrorEnvelope> & {
      detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
    };
    if (parsed?.error?.message) {
      return new DrapeApiError(
        parsed.error.message,
        res.status,
        parsed.error.code || 'API_ERROR',
        parsed.error.request_id ?? null,
      );
    }
    if (typeof parsed?.detail === 'string') {
      return new DrapeApiError(parsed.detail, res.status, 'VALIDATION_ERROR');
    }
    if (Array.isArray(parsed?.detail) && parsed.detail.length > 0) {
      const msg = parsed.detail.map((d) => d.msg || 'Invalid input').join('; ');
      return new DrapeApiError(msg, res.status, 'VALIDATION_ERROR');
    }
  } catch {
    // Fallback to raw text
  }
  return new DrapeApiError(
    text || `Request failed with HTTP ${res.status}`,
    res.status,
    res.status === 401 ? 'UNAUTHORIZED' : 'HTTP_ERROR',
  );
}

async function requestJson<T>(
  path: string,
  options: {
    method?: string;
    token?: string | null;
    body?: unknown;
    formData?: FormData;
    headers?: Record<string, string>;
    timeoutMs?: number;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    'X-Requested-With': 'DrapeAI-Web',
    ...(options.headers || {}),
  };

  if (options.token && options.token !== COOKIE_SESSION_SENTINEL) {
    headers.Authorization = `Bearer ${options.token}`;
  }

  let fetchBody: BodyInit | undefined;
  if (options.formData) {
    fetchBody = options.formData;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    fetchBody = JSON.stringify(options.body);
  }

  const controller = new AbortController();
  const onExternalAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) {
      controller.abort();
    } else {
      options.signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }
  const timeoutMs = options.timeoutMs ?? 25000;
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${getApiBasePrefix()}${path}`, {
      method: options.method || 'GET',
      headers,
      body: fetchBody,
      credentials: 'include',
      signal: controller.signal,
    });
  } catch (err) {
    if (err instanceof Error && err.name === 'AbortError') {
      throw new DrapeApiError('Request timed out or was cancelled.', 408, 'REQUEST_TIMEOUT');
    }
    throw err;
  } finally {
    globalThis.clearTimeout(timeoutId);
    options.signal?.removeEventListener('abort', onExternalAbort);
  }

  if (!res.ok) {
    const err = await parseErrorResponse(res);
    if (
      res.status === 401 &&
      options.token &&
      path !== '/auth/logout' &&
      path !== '/auth/session'
    ) {
      unauthorizedHandler?.();
    }
    throw err;
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export const drapeApi = {
  health(): Promise<HealthResponse> {
    return requestJson<HealthResponse>('/health');
  },

  createDevToken(payload: DevTokenRequest): Promise<TokenResponse> {
    return requestJson<TokenResponse>('/auth/dev-token', {
      method: 'POST',
      body: payload,
    });
  },

  authMe(token: string): Promise<AuthenticatedUserResponse> {
    return requestJson<AuthenticatedUserResponse>('/auth/me', { token });
  },

  authProviders(): Promise<AuthProvidersResponse> {
    return requestJson<AuthProvidersResponse>('/auth/providers');
  },

  createSession(token: string): Promise<SessionResponse> {
    return requestJson<SessionResponse>('/auth/session', {
      method: 'POST',
      token,
    });
  },

  createWsTicket(token: string, scanId: string): Promise<WsTicketResponse> {
    return requestJson<WsTicketResponse>('/auth/ws-ticket', {
      method: 'POST',
      token,
      body: { scan_id: scanId },
    });
  },

  logout(token: string): Promise<LogoutResponse> {
    return requestJson<LogoutResponse>('/auth/logout', {
      method: 'POST',
      token,
    });
  },

  getMe(token: string): Promise<UserMeResponse> {
    return requestJson<UserMeResponse>('/users/me', { token });
  },

  updateProfile(token: string, payload: ProfileUpdateRequest): Promise<ProfileResponse> {
    return requestJson<ProfileResponse>('/users/me/profile', {
      method: 'PATCH',
      token,
      body: payload,
    });
  },

  saveConsent(token: string, payload: ConsentRequest): Promise<ConsentResponse> {
    return requestJson<ConsentResponse>('/users/me/consent', {
      method: 'POST',
      token,
      body: payload,
    });
  },

  exportMyData(token: string): Promise<DataExportResponse> {
    return requestJson<DataExportResponse>('/users/me/export', { token });
  },

  deleteAccount(token: string): Promise<DeleteAccountResponse> {
    return requestJson<DeleteAccountResponse>('/users/me', {
      method: 'DELETE',
      token,
    });
  },

  createScan(
    token: string,
    payload: {
      primaryImage: File;
      macroImage?: File | null;
      labelImage?: File | null;
      occasion?: string;
      season?: string;
      weather?: string;
      notes?: string;
      saveToWardrobe?: boolean;
      idempotencyKey?: string;
      signal?: AbortSignal;
    },
  ): Promise<ScanResponse> {
    const fd = new FormData();
    fd.append('primary_image', payload.primaryImage);
    if (payload.macroImage) fd.append('macro_image', payload.macroImage);
    if (payload.labelImage) fd.append('label_image', payload.labelImage);
    if (payload.occasion) fd.append('occasion', payload.occasion);
    if (payload.season) fd.append('season', payload.season);
    if (payload.weather) fd.append('weather', payload.weather);
    if (payload.notes) fd.append('notes', payload.notes);
    fd.append('save_to_wardrobe', String(Boolean(payload.saveToWardrobe)));

    const headers: Record<string, string> = {};
    if (payload.idempotencyKey) {
      headers['Idempotency-Key'] = payload.idempotencyKey;
    }

    return requestJson<ScanResponse>('/scans', {
      method: 'POST',
      token,
      formData: fd,
      headers,
      timeoutMs: 60000,
      signal: payload.signal,
    });
  },

  listScans(token: string, limit = 20, offset = 0): Promise<ScanListResponse> {
    return requestJson<ScanListResponse>(`/scans?limit=${limit}&offset=${offset}`, { token });
  },

  getScan(token: string, scanId: string): Promise<ScanResponse> {
    return requestJson<ScanResponse>(`/scans/${encodeURIComponent(scanId)}`, { token });
  },

  deleteScan(token: string, scanId: string): Promise<void> {
    return requestJson<void>(`/scans/${encodeURIComponent(scanId)}`, {
      method: 'DELETE',
      token,
    });
  },

  listWardrobes(token: string): Promise<WardrobeResponse[]> {
    return requestJson<WardrobeResponse[]>('/wardrobes', { token });
  },

  listWardrobeGarments(
    token: string,
    filters: {
      garment_type?: string;
      cultural_category?: string;
      season?: string;
      formality?: string;
      fabric?: string;
      q?: string;
      limit?: number;
      offset?: number;
    } = {},
  ): Promise<WardrobeGarmentListResponse> {
    const params = new URLSearchParams();
    if (filters.garment_type) params.set('garment_type', filters.garment_type);
    if (filters.cultural_category) params.set('cultural_category', filters.cultural_category);
    if (filters.season) params.set('season', filters.season);
    if (filters.formality) params.set('formality', filters.formality);
    if (filters.fabric) params.set('fabric', filters.fabric);
    if (filters.q) params.set('q', filters.q);
    if (filters.limit !== undefined) params.set('limit', String(filters.limit));
    if (filters.offset !== undefined) params.set('offset', String(filters.offset));
    const qs = params.toString();
    return requestJson<WardrobeGarmentListResponse>(`/wardrobes/garments${qs ? `?${qs}` : ''}`, {
      token,
    });
  },

  saveGarmentToWardrobe(
    token: string,
    payload: SaveToWardrobeRequest,
  ): Promise<WardrobeGarmentResponse> {
    return requestJson<WardrobeGarmentResponse>('/wardrobes/garments', {
      method: 'POST',
      token,
      body: payload,
    });
  },

  updateWardrobeGarment(
    token: string,
    garmentId: string,
    payload: WardrobeGarmentUpdateRequest,
  ): Promise<WardrobeGarmentResponse> {
    return requestJson<WardrobeGarmentResponse>(`/wardrobes/garments/${encodeURIComponent(garmentId)}`, {
      method: 'PATCH',
      token,
      body: payload,
    });
  },

  removeGarmentFromWardrobe(token: string, garmentId: string): Promise<void> {
    return requestJson<void>(`/wardrobes/garments/${encodeURIComponent(garmentId)}`, {
      method: 'DELETE',
      token,
    });
  },

  outfitsFromWardrobe(
    token: string,
    payload: WardrobeOutfitsRequest,
  ): Promise<OutfitListResponse> {
    return requestJson<OutfitListResponse>('/outfits/from-wardrobe', {
      method: 'POST',
      token,
      body: payload,
    });
  },

  buildOutfit(token: string, payload: BuildOutfitRequest): Promise<OutfitResponse> {
    return requestJson<OutfitResponse>('/outfits/build', {
      method: 'POST',
      token,
      body: payload,
    });
  },

  submitOutfitFeedback(
    token: string,
    outfitId: string,
    action: FeedbackAction,
    notes?: string,
  ): Promise<OutfitFeedbackResponse> {
    return requestJson<OutfitFeedbackResponse>(
      `/outfits/${encodeURIComponent(outfitId)}/feedback`,
      {
        method: 'POST',
        token,
        body: { action, notes: notes || null },
      },
    );
  },
};

/**
 * Subscribe to live scan DEEP-pass updates.
 * Exchanges the Bearer token for a short-lived, single-use, scan-scoped ticket
 * before opening `/v1/ws/scans/{id}?ticket=...`, so long-lived JWTs never appear
 * in WebSocket URLs or server access logs, with polling fallback if WS drops.
 */
export function subscribeToScanUpdates(
  scanId: string,
  token: string,
  handlers: {
    onUpdate: (scan: ScanResponse) => void;
    onError?: (err: Error) => void;
  },
): () => void {
  let cancelled = false;
  let ws: WebSocket | null = null;
  let pollTimer: number | null = null;
  let terminalReached = false;

  const stopAll = () => {
    cancelled = true;
    if (pollTimer !== null) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      ws.close();
    }
  };

  const startPolling = (attemptsLeft = 50) => {
    if (cancelled || terminalReached || attemptsLeft <= 0) return;
    pollTimer = window.setTimeout(async () => {
      if (cancelled || terminalReached) return;
      try {
        const latest = await drapeApi.getScan(token, scanId);
        if (cancelled) return;
        handlers.onUpdate(latest);
        if (latest.status === 'completed' || latest.status === 'failed') {
          terminalReached = true;
          return;
        }
        startPolling(attemptsLeft - 1);
      } catch (err) {
        if (!cancelled) {
          handlers.onError?.(err instanceof Error ? err : new Error('Polling scan failed'));
        }
      }
    }, 600);
  };

  void (async () => {
    try {
      const { ticket } = await drapeApi.createWsTicket(token, scanId);
      if (cancelled || terminalReached) return;
      const storedOrigin = loadStoredApiOrigin().replace(/\/+$/, '');
      const httpBase = storedOrigin || window.location.origin;
      const wsBase = httpBase.replace(/^http:/i, 'ws:').replace(/^https:/i, 'wss:');
      const wsUrl = `${wsBase}/v1/ws/scans/${encodeURIComponent(scanId)}?ticket=${encodeURIComponent(ticket)}`;
      ws = new WebSocket(wsUrl);

      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const payload = JSON.parse(String(event.data)) as ScanResponse & { error?: string };
          if (payload.error && !payload.scan_id) {
            startPolling();
            return;
          }
          handlers.onUpdate(payload);
          if (payload.status === 'completed' || payload.status === 'failed') {
            terminalReached = true;
            ws?.close();
          }
        } catch {
          // Ignore malformed frame and rely on poll fallback
        }
      };

      ws.onerror = () => {
        if (!cancelled && !terminalReached) {
          startPolling();
        }
      };

      ws.onclose = () => {
        if (!cancelled && !terminalReached) {
          startPolling();
        }
      };
    } catch {
      if (!cancelled && !terminalReached) {
        startPolling();
      }
    }
  })();

  return stopAll;
}

