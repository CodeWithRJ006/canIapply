import type { components } from './schema';

export type Schemas = components['schemas'];
export type FitCheckResponse = components['schemas']['FitCheckResponse'];
export type FitRequest = components['schemas']['FitRequest'];
export type SamplesResponse = components['schemas']['SamplesResponse'];
export type RequirementRow = components['schemas']['RequirementRow'];
export type HighlightItem = components['schemas']['HighlightItem'];
export type SearchHitOut = components['schemas']['SearchHitOut'];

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
  const url = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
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
