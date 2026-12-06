const TOKEN_KEY = 'drapeai.web.access_token';
const ORIGIN_KEY = 'drapeai.web.api_origin';

export function loadStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function saveStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export function loadStoredApiOrigin(): string {
  const envOrigin = (import.meta.env.VITE_API_ORIGIN as string | undefined)?.trim() || '';
  try {
    return window.localStorage.getItem(ORIGIN_KEY) ?? envOrigin;
  } catch {
    return envOrigin;
  }
}

export function saveStoredApiOrigin(origin: string): void {
  try {
    const trimmed = origin.trim().replace(/\/+$/, '');
    if (trimmed) {
      window.localStorage.setItem(ORIGIN_KEY, trimmed);
    } else {
      window.localStorage.removeItem(ORIGIN_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

