// Thin API client. The access token lives only in memory; the refresh token is an httpOnly cookie.
let accessToken = '';
let onSignedOut: () => void = () => {};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function setSignedOutHandler(fn: () => void) {
  onSignedOut = fn;
}

export function setToken(token: string) {
  accessToken = token;
}

async function readError(response: Response) {
  try {
    const body = await response.json();
    if (typeof body.detail === 'string') return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d: { msg: string }) => d.msg).join('; ');
  } catch {
    /* not JSON */
  }
  return response.statusText || 'Request failed';
}

export async function refresh(): Promise<boolean> {
  const r = await fetch('/api/v1/auth/refresh', {
    method: 'POST',
    headers: { 'X-Practice-Session': '1' },
    credentials: 'same-origin',
  });
  if (!r.ok) return false;
  accessToken = (await r.json()).access_token;
  return true;
}

export async function api<T = any>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal; raw?: boolean } = {},
  retried = false,
): Promise<T> {
  const isForm = options.body instanceof FormData;
  const response = await fetch('/api/v1' + path, {
    method: options.method || 'GET',
    signal: options.signal,
    credentials: 'same-origin',
    headers: {
      ...(accessToken ? { Authorization: 'Bearer ' + accessToken } : {}),
      ...(options.body && !isForm ? { 'Content-Type': 'application/json' } : {}),
      ...(path.startsWith('/auth/') ? { 'X-Practice-Session': '1' } : {}),
    },
    body: isForm ? (options.body as FormData) : options.body ? JSON.stringify(options.body) : undefined,
  });
  if (response.status === 401 && !retried && !path.startsWith('/auth/')) {
    if (await refresh()) return api<T>(path, options, true);
    onSignedOut();
  }
  if (!response.ok) throw new ApiError(response.status, await readError(response));
  if (options.raw) return response as unknown as T;
  return (response.status === 204 ? null : await response.json()) as T;
}

export async function fetchBlobUrl(path: string, signal?: AbortSignal) {
  const response = await api<Response>(path, { signal, raw: true });
  return URL.createObjectURL(await response.blob());
}

export async function login(email: string, password: string) {
  const result = await api<{ access_token: string }>('/auth/login', { method: 'POST', body: { email, password } });
  accessToken = result.access_token;
}

export async function register(email: string, password: string) {
  await api('/auth/register', { method: 'POST', body: { email, password } });
  await login(email, password);
}

export async function logout() {
  try {
    await api('/auth/logout', { method: 'POST' });
  } finally {
    accessToken = '';
  }
}

export type Firm = { id: string; name: string; role: string };
export type Workspace = { id: string; firm_id: string; name: string; description: string; role: string; index_version: number };
export type Doc = {
  id: string; filename: string; mime_type: string; size_bytes: number; page_count: number | null;
  status: 'queued' | 'processing' | 'ready' | 'failed'; created_at: number;
  job_stage?: string; job_attempts?: number; job_error_code?: string | null; job_error_message?: string | null;
};
export type Citation = {
  document_id: string; filename: string; page_number: number; chunk_id: string; supporting_text: string; quote?: string | null;
};
export type Answer = {
  answer: string; answer_status: 'answered' | 'partial' | 'conflict' | 'not_found' | 'evidence_only';
  claims: { text: string; citations: Citation[] }[]; citations: Citation[];
  conflicts: { description: string; citations: Citation[] }[]; limitations: string[];
  retrieval_metadata: { cache_hit: boolean; duration_ms: number; provider: string; candidate_chunks: number };
};
