import type {
  AgentConfigStatus,
  AgentLog,
  CategoryMeta,
  EntityNode,
  Investigation,
  PersonProfileResponse,
  RelationshipEdge,
  ShortestPathResult,
} from './types';

const BASE = '/api';

let fallbackSessionId = `sess_${Math.random().toString(36).slice(2, 14)}`;
function getSessionId(): string {
  try {
    const key = 'nexus_intel_session_id';
    let sid = window.localStorage.getItem(key);
    if (!sid) {
      sid = `sess_${Math.random().toString(36).slice(2, 14)}${Date.now().toString(36)}`;
      window.localStorage.setItem(key, sid);
    }
    return sid;
  } catch {
    return fallbackSessionId;
  }
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
  }
}

async function request<T>(path: string, init?: RequestInit, retries = 2): Promise<T> {
  const method = (init?.method || 'GET').toUpperCase();
  const isIdempotent = method === 'GET';
  const maxAttempts = isIdempotent ? retries + 1 : 1;
  let lastError: Error | null = null;

  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      const resp = await fetchWithTimeout(
        `${BASE}${path}`,
        {
          credentials: 'same-origin',
          headers: {
            'Content-Type': 'application/json',
            'X-Session-Id': getSessionId(),
            ...(init?.headers || {}),
          },
          ...init,
        },
        18000
      );

      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        const msg = body.error || `Server returned ${resp.status}. Please try again.`;
        if (isIdempotent && resp.status >= 502 && attempt < maxAttempts - 1) {
          await new Promise((r) => setTimeout(r, 400 * Math.pow(2, attempt)));
          continue;
        }
        throw new Error(msg);
      }
      return await resp.json();
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        lastError = new Error('Request timed out. The server may be waking up or busy—please retry.');
      } else if (err instanceof TypeError) {
        lastError = new Error(
          'Unable to reach the NEXUS INTEL API server. Please check your connection and try again.'
        );
      } else {
        lastError = err instanceof Error ? err : new Error('Unexpected network error');
      }

      if (isIdempotent && attempt < maxAttempts - 1) {
        await new Promise((r) => setTimeout(r, 450 * Math.pow(2, attempt)));
        continue;
      }
      throw lastError;
    }
  }
  throw lastError || new Error('Request failed');
}

export const api = {
  getConfig: () => request<AgentConfigStatus>('/config'),
  updateConfig: (payload: Record<string, string>) =>
    request<AgentConfigStatus>('/config', { method: 'POST', body: JSON.stringify(payload) }),

  listInvestigations: () =>
    request<{
      investigations: Investigation[];
      categories: Record<string, CategoryMeta>;
    }>('/investigations'),

  createInvestigation: (payload: {
    company_name: string;
    company_website?: string;
    target_input_name: string;
    target_input_title: string;
    sales_offering?: string;
    depth_mode: string;
  }) => request<Investigation>('/investigations', { method: 'POST', body: JSON.stringify(payload) }),

  getInvestigation: (id: string) =>
    request<{
      investigation: Investigation;
      nodes: EntityNode[];
      edges: RelationshipEdge[];
      logs: AgentLog[];
      categories: Record<string, CategoryMeta>;
    }>(`/investigations/${id}`),

  deleteInvestigation: (id: string) =>
    request<{ deleted: boolean }>(`/investigations/${id}`, { method: 'DELETE' }),

  pauseInvestigation: (id: string) =>
    request<{ status: string }>(`/investigations/${id}/pause`, { method: 'POST' }),

  resumeInvestigation: (id: string) =>
    request<{ status: string }>(`/investigations/${id}/resume`, { method: 'POST' }),

  expandNode: (invId: string, nodeId: string) =>
    request<{ status: string; node_id: string }>(`/investigations/${invId}/nodes/${nodeId}/expand`, {
      method: 'POST',
    }),

  getPersonProfile: (invId: string, nodeId: string) =>
    request<PersonProfileResponse>(`/investigations/${invId}/nodes/${nodeId}`),

  findShortestPath: (invId: string, source: string, target: string, confirmedOnly = false) =>
    request<ShortestPathResult>(
      `/investigations/${invId}/path?source=${encodeURIComponent(source)}&target=${encodeURIComponent(target)}&confirmed_only=${confirmedOnly ? '1' : '0'}`
    ),

  resetDemos: () => request<{ restored: string[] }>('/demo/reset', { method: 'POST' }),
};
