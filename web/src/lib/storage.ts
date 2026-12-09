const TOKEN_KEY = 'drapeai.web.access_token';
const ORIGIN_KEY = 'drapeai.web.api_origin';
const LOCAL_DEV_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]']);

export const COOKIE_SESSION_SENTINEL = '__http_only_cookie__';

export function clearLegacyStoredTokens(): void {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export function loadStoredToken(): string | null {
  clearLegacyStoredTokens();
  return null;
}

export function saveStoredToken(_token: string | null): void {
  // Never persist bearer JWTs into JS-readable Web Storage; sessions live in HttpOnly cookies or React memory.
  clearLegacyStoredTokens();
}

export function validateApiOrigin(raw: string): string {
  const trimmed = raw.trim().replace(/\/+$/, '');
  if (!trimmed) return '';

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error('Enter a valid URL such as https://api.example.com or http://127.0.0.1:8000.');
  }

  if (parsed.username || parsed.password) {
    throw new Error('Backend URL must not contain embedded credentials.');
  }
  if ((parsed.pathname && parsed.pathname !== '/') || parsed.search || parsed.hash) {
    throw new Error('Backend URL must be an origin only (no path, query string, or fragment).');
  }
  if (parsed.protocol === 'https:') {
    return parsed.origin;
  }
  if (parsed.protocol === 'http:' && LOCAL_DEV_HOSTS.has(parsed.hostname)) {
    return parsed.origin;
  }
  throw new Error('Remote backend URLs must use HTTPS; HTTP is only allowed for localhost/127.0.0.1.');
}

export function loadStoredApiOrigin(): string {
  const rawEnv = (import.meta.env.VITE_API_ORIGIN as string | undefined)?.trim() || '';
  let envOrigin = '';
  try {
    envOrigin = validateApiOrigin(rawEnv);
  } catch {
    envOrigin = '';
  }

  try {
    // Remove any persistent localStorage override left by older builds
    window.localStorage.removeItem(ORIGIN_KEY);
    if (!import.meta.env.DEV) {
      return envOrigin;
    }
    const sessionOverride = window.sessionStorage.getItem(ORIGIN_KEY);
    if (!sessionOverride) return envOrigin;
    try {
      return validateApiOrigin(sessionOverride);
    } catch {
      window.sessionStorage.removeItem(ORIGIN_KEY);
      return envOrigin;
    }
  } catch {
    return envOrigin;
  }
}

export function saveStoredApiOrigin(origin: string): string {
  if (!import.meta.env.DEV) {
    throw new Error('Custom backend URL overrides are disabled in production builds.');
  }
  const normalized = validateApiOrigin(origin);
  clearLegacyStoredTokens();
  try {
    window.localStorage.removeItem(ORIGIN_KEY);
    if (normalized) {
      window.sessionStorage.setItem(ORIGIN_KEY, normalized);
    } else {
      window.sessionStorage.removeItem(ORIGIN_KEY);
    }
  } catch {
    // Ignore storage errors
  }
  return normalized;
}
