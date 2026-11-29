import type { components } from './schema';

export type Schemas = components['schemas'];
export type FitCheckResponse = components['schemas']['FitCheckResponse'];
export type FitRequest = components['schemas']['FitRequest'];
export type SamplesResponse = components['schemas']['SamplesResponse'];
export type RequirementRow = components['schemas']['RequirementRow'];
export type HighlightItem = components['schemas']['HighlightItem'];
export type SearchHitOut = components['schemas']['SearchHitOut'];
export type CompareHitOut = components['schemas']['CompareHitOut'];
export type CompareResponse = components['schemas']['CompareResponse'];
export type FacetsResponse = components['schemas']['FacetsResponse'];
export type CityFacet = components['schemas']['CityFacet'];
export type EvalRunOut = components['schemas']['EvalRunOut'];
export type EvalRunDetailOut = components['schemas']['EvalRunDetailOut'];
export type MethodologyOut = components['schemas']['MethodologyOut'];

export interface SkillEvidencePayload {
  required_evidenced?: number;
  required_total?: number;
  preferred_evidenced?: number;
  preferred_total?: number;
  evidenced_skills?: string[];
  not_evidenced_skills?: string[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public statusText: string,
    public data: unknown
  ) {
    super(`API Error ${status}: ${statusText}`);
    this.name = 'ApiError';
  }
}

export async function apiClient<T>(
  endpoint: string,
  options?: RequestInit
): Promise<T> {
  const base =
    typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
      ? window.location.origin
      : '';
  const path = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = endpoint.startsWith('http') ? endpoint : `${base}${path}`;
  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!response.ok) {
    let errorData: unknown;
    try {
      errorData = await response.json();
    } catch {
      errorData = await response.text();
    }
    throw new ApiError(response.status, response.statusText, errorData);
  }

  return response.json() as Promise<T>;
}

export async function fetchSamples(): Promise<SamplesResponse> {
  return apiClient<SamplesResponse>('/api/samples');
}

export async function submitFitCheck(payload: FitRequest): Promise<FitCheckResponse> {
  return apiClient<FitCheckResponse>('/api/fit', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchFacets(): Promise<FacetsResponse> {
  return apiClient<FacetsResponse>('/api/facets');
}

export interface CompareQueryParams {
  q?: string;
  city?: string;
  remote?: boolean | null;
  include_remote?: boolean;
}

export async function fetchCompareJobs(params: CompareQueryParams): Promise<CompareResponse> {
  const sp = new URLSearchParams();
  if (params.q && params.q.trim()) {
    sp.set('q', params.q.trim());
  }
  if (params.city && params.city.trim()) {
    sp.set('city', params.city.trim());
  }
  if (params.remote !== undefined && params.remote !== null) {
    sp.set('remote', String(params.remote));
  }
  if (params.include_remote) {
    sp.set('include_remote', 'true');
  }

  const qs = sp.toString();
  return apiClient<CompareResponse>(`/api/jobs/compare${qs ? `?${qs}` : ''}`);
}

export async function fetchEvalRuns(suite?: string): Promise<EvalRunOut[]> {
  const qs = suite ? `?suite=${encodeURIComponent(suite)}` : '';
  return apiClient<EvalRunOut[]>(`/api/evals/runs${qs}`);
}

export async function fetchEvalRun(id: number): Promise<EvalRunDetailOut> {
  return apiClient<EvalRunDetailOut>(`/api/evals/runs/${id}`);
}

export async function fetchMethodology(): Promise<MethodologyOut> {
  return apiClient<MethodologyOut>('/api/evals/methodology');
}
