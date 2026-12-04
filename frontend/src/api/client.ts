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
export type JobListResponse = components['schemas']['JobListResponse'];
export type SavedJobOut = components['schemas']['SavedJobOut'];
export type SavedActionResponse = components['schemas']['SavedActionResponse'];
export type ChatRequest = components['schemas']['ChatRequest'];
export type ChatResponse = components['schemas']['ChatResponse'];
export type StepOut = components['schemas']['StepOut'];
export type ReplyOut = components['schemas']['ReplyOut'];
export interface ChatPreferencesResponse {
  preferences: Record<string, unknown>;
}
export type IndexStatusOut = components['schemas']['IndexStatusOut'];
export type IngestRunOut = components['schemas']['IngestRunOut'];
export type IndexTotals = components['schemas']['IndexTotals'];

export interface VerifiedEvidenceItem {
  quote: string;
  start: number;
  end: number;
  source: 'description' | 'location_raw' | null;
  verified: boolean;
}

export interface JobFactsOut {
  city: string | null;
  country: string | null;
  is_remote: boolean | null;
  employment_type: string;
  grad_year_min: number | null;
  grad_year_max: number | null;
  degree_requirements: string[];
  stipend_text: string | null;
  confidence: Record<string, number>;
  evidence_failures: Record<string, unknown>;
}

export interface JobDetailOut {
  id: number;
  title: string;
  company: string;
  location_raw: string | null;
  url: string | null;
  description_text: string | null;
  posted_at: string | null;
  status: string;
  facts: JobFactsOut | null;
  evidence: Record<string, VerifiedEvidenceItem>;
}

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
    const rawText = await response.text();
    let errorData: unknown = rawText;
    if (rawText) {
      try {
        errorData = JSON.parse(rawText);
      } catch {
        errorData = rawText;
      }
    }
    throw new ApiError(response.status, response.statusText, errorData);
  }

  return response.json() as Promise<T>;
}

export async function fetchSamples(): Promise<SamplesResponse> {
  return apiClient<SamplesResponse>('/api/samples');
}

export interface ExtractResumeResponse {
  text: string;
  filename: string;
  char_count: number;
}

export async function extractResumeFromFile(file: File): Promise<ExtractResumeResponse> {
  const base =
    typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
      ? window.location.origin
      : '';
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch(`${base}/api/fit/extract-resume`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const rawText = await response.text();
    let errorData: unknown = rawText;
    if (rawText) {
      try {
        errorData = JSON.parse(rawText);
      } catch {
        errorData = rawText;
      }
    }
    throw new ApiError(response.status, response.statusText, errorData);
  }

  return response.json() as Promise<ExtractResumeResponse>;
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

export interface ExplorerQueryParams {
  q?: string;
  mode?: 'keyword' | 'vector' | 'hybrid' | 'hybrid_filtered';
  city?: string;
  remote?: boolean | null;
  include_remote?: boolean;
  type?: 'internship' | 'full_time' | 'contract' | 'unknown';
  grad_year?: number | null;
  page?: number;
  page_size?: number;
  sort?: 'relevance' | 'posted_desc' | 'posted_asc';
}

export async function fetchJobs(params: ExplorerQueryParams): Promise<JobListResponse> {
  const sp = new URLSearchParams();
  if (params.q && params.q.trim()) sp.set('q', params.q.trim());
  if (params.mode) sp.set('mode', params.mode);
  if (params.city && params.city.trim()) sp.set('city', params.city.trim());
  if (params.remote !== undefined && params.remote !== null) sp.set('remote', String(params.remote));
  if (params.include_remote) sp.set('include_remote', 'true');
  if (params.type) sp.set('type', params.type);
  if (params.grad_year !== undefined && params.grad_year !== null) sp.set('grad_year', String(params.grad_year));
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  if (params.sort) sp.set('sort', params.sort);

  const qs = sp.toString();
  return apiClient<JobListResponse>(`/api/jobs${qs ? `?${qs}` : ''}`);
}

export async function fetchJobDetails(id: number): Promise<JobDetailOut> {
  return apiClient<JobDetailOut>(`/api/jobs/${id}`);
}

export async function fetchSavedJobs(): Promise<SavedJobOut[]> {
  return apiClient<SavedJobOut[]>('/api/saved');
}

export async function saveJob(jobId: number): Promise<SavedActionResponse> {
  return apiClient<SavedActionResponse>(`/api/saved/${jobId}`, { method: 'POST' });
}

export async function unsaveJob(jobId: number): Promise<SavedActionResponse> {
  return apiClient<SavedActionResponse>(`/api/saved/${jobId}`, { method: 'DELETE' });
}

export async function sendChatMessage(
  message: string,
  resumeText?: string
): Promise<ChatResponse> {
  const payload: ChatRequest = {
    message,
    resume_text: resumeText && resumeText.trim() ? resumeText : undefined,
  };
  return apiClient<ChatResponse>('/api/chat', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchChatPreferences(): Promise<ChatPreferencesResponse> {
  return apiClient<ChatPreferencesResponse>('/api/chat/preferences');
}

export async function deleteChatPreference(key: string): Promise<ChatPreferencesResponse> {
  return apiClient<ChatPreferencesResponse>(`/api/chat/preferences/${encodeURIComponent(key)}`, {
    method: 'DELETE',
  });
}

export async function fetchIndexStatus(): Promise<IndexStatusOut> {
  return apiClient<IndexStatusOut>('/api/index/status');
}
