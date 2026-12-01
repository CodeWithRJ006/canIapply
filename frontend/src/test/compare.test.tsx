import React, { useEffect } from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { JobsPage } from '../pages/JobsPage';
import type { CompareResponse, FacetsResponse } from '../api/client';

const mockFacets: FacetsResponse = {
  cities: [
    { city: 'Bengaluru', count: 14 },
    { city: 'Pune', count: 8 },
    { city: 'Hyderabad', count: 12 },
  ],
  employment_types: [
    { employment_type: 'full_time', count: 30 },
    { employment_type: 'internship', count: 10 },
  ],
};

const mockCompareResponse: CompareResponse = {
  keyword: [
    {
      job_id: 101,
      title: 'Python Backend Engineer',
      company: 'BangaloreTech',
      city: 'Bengaluru',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-01T10:00:00Z',
      score: 0.85,
      rank: 1,
      eligibility_stated: true,
      url: 'https://example.com/job/101',
      violates: [],
    },
    {
      job_id: 102,
      title: 'Senior Python Architect',
      company: 'PuneInfotech',
      city: 'Pune',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-02T10:00:00Z',
      score: 0.72,
      rank: 2,
      eligibility_stated: false,
      url: 'https://example.com/job/102',
      violates: ['city: Pune'],
    },
  ],
  vector: [
    {
      job_id: 102,
      title: 'Senior Python Architect',
      company: 'PuneInfotech',
      city: 'Pune',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-02T10:00:00Z',
      score: 0.95,
      rank: 1,
      eligibility_stated: false,
      url: 'https://example.com/job/102',
      violates: ['city: Pune'],
    },
  ],
  hybrid: [
    {
      job_id: 102,
      title: 'Senior Python Architect',
      company: 'PuneInfotech',
      city: 'Pune',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-02T10:00:00Z',
      score: 0.032,
      rank: 1,
      eligibility_stated: false,
      url: 'https://example.com/job/102',
      violates: ['city: Pune'],
    },
  ],
  hybrid_filtered: [
    {
      job_id: 101,
      title: 'Python Backend Engineer',
      company: 'BangaloreTech',
      city: 'Bengaluru',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-01T10:00:00Z',
      score: 0.032,
      rank: 1,
      eligibility_stated: true,
      url: 'https://example.com/job/101',
      violates: [],
    },
  ],
};

let lastCompareUrl: URL | null = null;

const server = setupServer(
  http.get('/api/facets', () => {
    return HttpResponse.json(mockFacets);
  }),
  http.get('/api/jobs/compare', ({ request }) => {
    lastCompareUrl = new URL(request.url);
    return HttpResponse.json(mockCompareResponse);
  })
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  lastCompareUrl = null;
});
afterAll(() => server.close());

// Helper component to track current location search params
const LocationTracker: React.FC<{ onLocationChange: (search: string) => void }> = ({
  onLocationChange,
}) => {
  const location = useLocation();
  useEffect(() => {
    onLocationChange(location.search);
  }, [location.search, onLocationChange]);
  return null;
};

describe('JobsPage Compare View', () => {
  it('initializes control state from URL search parameters (URL -> Controls)', async () => {
    render(
      <MemoryRouter
        initialEntries={['/jobs?q=python&city=Bengaluru&remote=true&include_remote=true']}
      >
        <JobsPage />
      </MemoryRouter>
    );

    const queryInput = screen.getByTestId('compare-query-input') as HTMLInputElement;
    expect(queryInput.value).toBe('python');

    const citySelect = (await screen.findByTestId('compare-city-select')) as HTMLSelectElement;
    expect(citySelect.value).toBe('Bengaluru');

    const remoteToggle = screen.getByTestId('compare-remote-toggle');
    expect(remoteToggle).toHaveAttribute('aria-pressed', 'true');

    const includeRemoteCheckbox = screen.getByTestId(
      'compare-include-remote-checkbox'
    ) as HTMLInputElement;
    expect(includeRemoteCheckbox.checked).toBe(true);
  });

  it('synchronizes control actions back to URL search parameters (Controls -> URL)', async () => {
    let currentSearch = '';

    render(
      <MemoryRouter initialEntries={['/jobs']}>
        <LocationTracker onLocationChange={(s) => (currentSearch = s)} />
        <JobsPage />
      </MemoryRouter>
    );

    // 1. City Select
    const citySelect = (await screen.findByTestId('compare-city-select')) as HTMLSelectElement;
    await screen.findByRole('option', { name: /Pune/i });
    fireEvent.change(citySelect, { target: { value: 'Pune' } });
    await waitFor(() => {
      expect(currentSearch).toContain('city=Pune');
    });

    // 2. Remote Toggle
    const remoteToggle = screen.getByTestId('compare-remote-toggle');
    fireEvent.click(remoteToggle);
    await waitFor(() => {
      expect(currentSearch).toContain('remote=true');
    });

    // 3. Include Remote Checkbox
    const includeRemoteCheckbox = screen.getByTestId('compare-include-remote-checkbox');
    fireEvent.click(includeRemoteCheckbox);
    await waitFor(() => {
      expect(currentSearch).toContain('include_remote=true');
    });

    // 4. Query Input (debounced 300ms)
    const queryInput = screen.getByTestId('compare-query-input');
    fireEvent.change(queryInput, { target: { value: 'FastAPI' } });

    await waitFor(
      () => {
        expect(currentSearch).toContain('q=FastAPI');
      },
      { timeout: 1000 }
    );

    // 5. Reset button clears all parameters
    const resetButton = screen.getByTestId('compare-reset-button');
    fireEvent.click(resetButton);

    await waitFor(() => {
      expect(currentSearch).toBe('');
    });
  });

  it('sends correct query parameters to /api/jobs/compare', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?q=engineer&city=Pune&remote=true&include_remote=true']}>
        <JobsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(lastCompareUrl).not.toBeNull();
    });

    expect(lastCompareUrl?.searchParams.get('q')).toBe('engineer');
    expect(lastCompareUrl?.searchParams.get('city')).toBe('Pune');
    expect(lastCompareUrl?.searchParams.get('remote')).toBe('true');
    expect(lastCompareUrl?.searchParams.get('include_remote')).toBe('true');
  });

  it('renders four columns with exact mode names and violation counts', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?q=python']}>
        <JobsPage />
      </MemoryRouter>
    );

    // Four column modes
    const kwCol = await screen.findByTestId('compare-column-keyword');
    const vecCol = screen.getByTestId('compare-column-vector');
    const hybCol = screen.getByTestId('compare-column-hybrid');
    const fltCol = screen.getByTestId('compare-column-hybrid_filtered');

    expect(kwCol).toBeInTheDocument();
    expect(vecCol).toBeInTheDocument();
    expect(hybCol).toBeInTheDocument();
    expect(fltCol).toBeInTheDocument();

    // Mode name Rule 21 requirement
    expect(screen.getByText('PostgreSQL full-text search')).toBeInTheDocument();
    expect(screen.getByText('Vector')).toBeInTheDocument();
    expect(screen.getByText('Hybrid')).toBeInTheDocument();
    expect(screen.getByText('Hybrid + filters')).toBeInTheDocument();

    // Violation counts ('N/10 violate')
    const violationCountBadges = screen.getAllByTestId('column-violation-count');
    expect(violationCountBadges.length).toBe(4);
    // keyword has 1/10 violate, vector has 1/10, hybrid has 1/10, hybrid_filtered has 0/10
    expect(violationCountBadges[0]).toHaveTextContent('1/10 violate');
    expect(violationCountBadges[3]).toHaveTextContent('0/10 violate');
  });

  it('renders bad-coloured violation tags, NotStatedTag, and Open original links on hit cards', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?q=python']}>
        <JobsPage />
      </MemoryRouter>
    );

    // Wait for hits
    const hitCards = await screen.findAllByTestId('compare-hit-card');
    expect(hitCards.length).toBeGreaterThan(0);

    // Check bad-coloured violation tag ('city: Pune')
    const violationTags = screen.getAllByTestId('violation-tag');
    expect(violationTags.length).toBeGreaterThan(0);
    const tag = violationTags[0];
    expect(tag).toHaveTextContent('city: Pune');
    expect(tag.className).toContain('text-bad');
    expect(tag.className).toContain('border-bad');

    // NotStatedTag rendered where eligibility_stated is false
    const notStatedTags = screen.getAllByTestId('not-stated-tag');
    expect(notStatedTags.length).toBeGreaterThan(0);
    expect(notStatedTags[0]).toHaveTextContent(/Eligibility not stated/i);

    // Open original links
    const originalLinks = screen.getAllByTestId('open-original-link');
    expect(originalLinks.length).toBeGreaterThan(0);
    expect(originalLinks[0]).toHaveAttribute('href', 'https://example.com/job/101');
    expect(originalLinks[0]).toHaveAttribute('target', '_blank');
    expect(originalLinks[0]).toHaveAttribute('rel', 'noopener noreferrer');

    // Broadsheet caption
    const caption = screen.getByTestId('compare-caption');
    expect(caption).toHaveTextContent(
      'Violations are judged from extracted job facts here; the Evals page reports results against independently verified labels.'
    );
  });

  it('applies responsive CSS classes so columns stack at 375px mobile viewport', async () => {
    const { container } = render(
      <MemoryRouter initialEntries={['/jobs?q=python']}>
        <JobsPage />
      </MemoryRouter>
    );

    await screen.findByTestId('compare-column-keyword');

    // Find grid container
    const grid = container.querySelector('.grid-cols-1');
    expect(grid).not.toBeNull();
    expect(grid?.className).toContain('grid');
    expect(grid?.className).toContain('grid-cols-1');
    expect(grid?.className).toContain('md:grid-cols-2');
    expect(grid?.className).toContain('lg:grid-cols-4');
  });

  it('renders EmptyState when all comparison modes return empty results', async () => {
    server.use(
      http.get('/api/jobs/compare', () => {
        return HttpResponse.json({
          keyword: [],
          vector: [],
          hybrid: [],
          hybrid_filtered: [],
        });
      })
    );

    render(
      <MemoryRouter initialEntries={['/jobs?q=nonexistentquery']}>
        <JobsPage />
      </MemoryRouter>
    );

    const emptyState = await screen.findByTestId('empty-state');
    expect(emptyState).toBeInTheDocument();
    expect(emptyState).toHaveTextContent('No matching jobs found');
  });

  it('renders ErrorBanner on API failure and allows retry', async () => {
    let callCount = 0;
    server.use(
      http.get('/api/jobs/compare', () => {
        callCount++;
        if (callCount === 1) {
          return new HttpResponse(null, { status: 500, statusText: 'Internal Server Error' });
        }
        return HttpResponse.json(mockCompareResponse);
      })
    );

    render(
      <MemoryRouter initialEntries={['/jobs?q=test']}>
        <JobsPage />
      </MemoryRouter>
    );

    const errorBanner = await screen.findByTestId('error-banner');
    expect(errorBanner).toBeInTheDocument();
    expect(errorBanner).toHaveTextContent(/API Error 500/i);

    const retryButton = screen.getByTestId('retry-button');
    fireEvent.click(retryButton);

    const kwCol = await screen.findByTestId('compare-column-keyword');
    expect(kwCol).toBeInTheDocument();
  });
});
