const TOKEN_KEY = 'stagepass_auth_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const text = await resp.text();
  let data: any = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!resp.ok) {
    throw new Error(data.detail || `Request failed (${resp.status})`);
  }
  return data as T;
}

export function formatUZS(amount: number): string {
  return `${Math.round(amount).toLocaleString('en-US')} UZS`;
}

export function parseEventDateBadge(eventDate: string): { month: string; day: string; formatted: string; time: string } {
  // Input format: "2026-12-26 19:30"
  const [datePart, timePart = '19:00'] = eventDate.split(' ');
  const [y, m, d] = (datePart || '2026-12-26').split('-').map(Number);
  const dt = new Date(y || 2026, (m || 12) - 1, d || 26);
  const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
  const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const month = months[dt.getMonth()] || 'DEC';
  const day = String(dt.getDate()).padStart(2, '0');
  const weekday = days[dt.getDay()] || 'Sat';
  return {
    month,
    day,
    time: timePart,
    formatted: `${weekday}, ${month[0]}${month.slice(1).toLowerCase()} ${dt.getDate()} · ${timePart}`,
  };
}
