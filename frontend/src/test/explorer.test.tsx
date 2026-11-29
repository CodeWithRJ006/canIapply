import React, { useEffect } from 'react';
import { render, screen, fireEvent, waitFor, within, act } from '@testing-library/react';
import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { JobsPage } from '../pages/JobsPage';
import type {
  FacetsResponse,
  JobListResponse,
  JobDetailOut,
  SavedJobOut,
} from '../api/client';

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

const mockHits: JobListResponse = {
  hits: [
    {
      job_id: 101,
      title: 'Python Backend Engineer',
      company: 'TechCorp',
      city: 'Bengaluru',
      is_remote: false,
      employment_type: 'full_time',
      posted_at: '2025-01-01T10:00:00Z',
      score: 0.95,
      rank: 1,
      eligibility_stated: true,
      url: 'https://example.com/job/101',
    },
    {
      job_id: 102,
      title: 'Senior Frontend Developer',
      company: 'WebSolutions',
      city: null,
      is_remote: true,
      employment_type: 'contract',
      posted_at: '2025-01-02T10:00:00Z',
      score: 0.88,
      rank: 2,
      eligibility_stated: false,
      url: 'https://example.com/job/102',
    },
  ],
  total: 2,
  page: 1,
  page_size: 20,
};

const mockJobDetail101: JobDetailOut = {
  id: 101,
  title: 'Python Backend Engineer',
  company: 'TechCorp',
  url: 'https://example.com/job/101',
  location_raw: 'Bengaluru, India',
  description_text: 'TechCorp is looking for a Python Backend Engineer in Bengaluru. Must have 2025 graduation.',
  posted_at: '2025-01-01T10:00:00Z',
  status: 'open',
  facts: {
    city: 'Bengaluru',
    country: 'India',
    is_remote: false,
    employment_type: 'full_time',
    grad_year_min: 2025,
    grad_year_max: 2025,
    degree_requirements: ['B.Tech'],
    stipend_text: null,
    confidence: {
      city: 0.95,
      is_remote: 1.0,
      employment_type: 0.9,
    },
    evidence_failures: {},
  },
  evidence: {
    city: {
      quote: 'in Bengaluru',
      verified: true,
      start: 50,
      end: 62,
      source: 'description',
    },
  },
};

const mockSavedJobs: SavedJobOut[] = [
  {
    job_id: 101,
    saved_at: '2025-01-03T12:00:00Z',
    title: 'Python Backend Engineer',
    company: 'TechCorp',
    city: 'Bengaluru',
    is_remote: false,
    employment_type: 'full_time',
    eligibility_stated: true,
    url: 'https://example.com/job/101',
    posted_at: '2025-01-01T10:00:00Z',
  },
];

let lastSearchUrl: URL | null = null;
let savedPostCalls: number[] = [];
let savedDeleteCalls: number[] = [];

const server = setupServer(
  http.get('/api/facets', () => {
    return HttpResponse.json(mockFacets);
  }),
  http.get('/api/jobs', ({ request }) => {
    lastSearchUrl = new URL(request.url);
    return HttpResponse.json(mockHits);
  }),
  http.get('/api/jobs/101', () => {
    return HttpResponse.json(mockJobDetail101);
  }),
  http.get('/api/saved', () => {
    return HttpResponse.json(mockSavedJobs);
  }),
  http.post('/api/saved/:id', ({ params }) => {
    const id = parseInt(params.id as string, 10);
    savedPostCalls.push(id);
    return HttpResponse.json({ ok: true, job_id: id });
  }),
  http.delete('/api/saved/:id', ({ params }) => {
    const id = parseInt(params.id as string, 10);
    savedDeleteCalls.push(id);
    return HttpResponse.json({ ok: true, job_id: id });
  })
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  lastSearchUrl = null;
  savedPostCalls = [];
  savedDeleteCalls = [];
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

describe('JobsPage Explorer & Saved Suite', () => {
  it('initializes control state from URL search parameters (URL -> Controls)', async () => {
    render(
      <MemoryRouter
        initialEntries={[
          '/jobs?tab=explorer&q=backend&mode=keyword&city=Bengaluru&remote=true&include_remote=true&type=full_time&grad_year=2025&sort=posted_desc',
        ]}
      >
        <JobsPage />
      </MemoryRouter>
    );

    const queryInput = screen.getByTestId('explorer-search-input') as HTMLInputElement;
    expect(queryInput.value).toBe('backend');

    const citySelect = (await screen.findByTestId('explorer-city-select')) as HTMLSelectElement;
    expect(citySelect.value).toBe('Bengaluru');

    const remoteToggle = screen.getByTestId('explorer-remote-toggle');
    expect(remoteToggle).toHaveTextContent(/✓ Remote only/i);

    const includeRemote = screen.getByTestId('explorer-include-remote') as HTMLInputElement;
    expect(includeRemote.checked).toBe(true);

    const typeSelect = screen.getByTestId('explorer-type-select') as HTMLSelectElement;
    expect(typeSelect.value).toBe('full_time');

    const gradYearInput = screen.getByTestId('explorer-grad-year-input') as HTMLInputElement;
    expect(gradYearInput.value).toBe('2025');

    const sortSelect = screen.getByTestId('explorer-sort-select') as HTMLSelectElement;
    expect(sortSelect.value).toBe('posted_desc');

    // Verify /api/jobs receives all filters
    await waitFor(() => {
      expect(lastSearchUrl).not.toBeNull();
      expect(lastSearchUrl?.searchParams.get('q')).toBe('backend');
      expect(lastSearchUrl?.searchParams.get('mode')).toBe('keyword');
      expect(lastSearchUrl?.searchParams.get('city')).toBe('Bengaluru');
      expect(lastSearchUrl?.searchParams.get('remote')).toBe('true');
      expect(lastSearchUrl?.searchParams.get('include_remote')).toBe('true');
      expect(lastSearchUrl?.searchParams.get('type')).toBe('full_time');
      expect(lastSearchUrl?.searchParams.get('grad_year')).toBe('2025');
      expect(lastSearchUrl?.searchParams.get('sort')).toBe('posted_desc');
    });
  });

  it('synchronizes control actions back to URL search parameters (Controls -> URL)', async () => {
    let currentSearch = '';
    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer']}>
        <LocationTracker onLocationChange={(s) => (currentSearch = s)} />
        <JobsPage />
      </MemoryRouter>
    );

    // 1. Mode segmented control
    const modeVectorBtn = screen.getByTestId('mode-btn-vector');
    fireEvent.click(modeVectorBtn);
    await waitFor(() => {
      expect(currentSearch).toContain('mode=vector');
    });

    // 2. City select
    await screen.findByTestId('explorer-city-select');
    const citySelect = screen.getByTestId('explorer-city-select');
    fireEvent.change(citySelect, { target: { value: 'Pune' } });
    await waitFor(() => {
      expect(currentSearch).toContain('city=Pune');
    });

    // 3. Remote toggle
    const remoteToggle = screen.getByTestId('explorer-remote-toggle');
    fireEvent.click(remoteToggle);
    await waitFor(() => {
      expect(currentSearch).toContain('remote=true');
    });

    // 4. Include remote checkbox
    const includeRemote = screen.getByTestId('explorer-include-remote');
    fireEvent.click(includeRemote);
    await waitFor(() => {
      expect(currentSearch).toContain('include_remote=true');
    });

    // 5. Employment type
    const typeSelect = screen.getByTestId('explorer-type-select');
    fireEvent.change(typeSelect, { target: { value: 'internship' } });
    await waitFor(() => {
      expect(currentSearch).toContain('type=internship');
    });

    // 6. Grad year
    const gradYearInput = screen.getByTestId('explorer-grad-year-input');
    fireEvent.change(gradYearInput, { target: { value: '2026' } });
    await waitFor(() => {
      expect(currentSearch).toContain('grad_year=2026');
    });

    // 7. Search input (debounced 300ms)
    const searchInput = screen.getByTestId('explorer-search-input');
    fireEvent.change(searchInput, { target: { value: 'react' } });
    await waitFor(
      () => {
        expect(currentSearch).toContain('q=react');
      },
      { timeout: 1000 }
    );
  });

  it('renders DataTable with columns and NotStatedTag for unstated eligibility', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer']}>
        <JobsPage />
      </MemoryRouter>
    );

    // Verify table headers
    const table = await screen.findByTestId('explorer-data-table');
    expect(table).toBeInTheDocument();

    const headers = screen.getAllByRole('columnheader');
    const headerTexts = headers.map((h) => h.textContent);
    expect(headerTexts).toEqual(
      expect.arrayContaining([
        expect.stringContaining('Title'),
        expect.stringContaining('Company'),
        expect.stringContaining('City'),
        expect.stringContaining('Remote'),
        expect.stringContaining('Type'),
        expect.stringContaining('Grad years'),
        expect.stringContaining('Posted'),
      ])
    );

    // Verify row contents
    const rows = screen.getAllByTestId('table-row');
    expect(rows.length).toBe(2);

    expect(within(rows[0]).getByText('Python Backend Engineer')).toBeInTheDocument();
    expect(within(rows[0]).getAllByText('TechCorp').length).toBeGreaterThan(0);
    expect(within(rows[0]).getByText('Bengaluru')).toBeInTheDocument();
    expect(within(rows[0]).getByText('Stated')).toBeInTheDocument();

    // Row 2 has unstated eligibility -> NotStatedTag
    expect(within(rows[1]).getByText('Senior Frontend Developer')).toBeInTheDocument();
    expect(within(rows[1]).getByTestId('not-stated-tag')).toBeInTheDocument();
    expect(within(rows[1]).getByText(/Eligibility not stated/i)).toBeInTheDocument();
  });

  it('supports sorting columns with aria-sort attribute', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer']}>
        <JobsPage />
      </MemoryRouter>
    );

    await screen.findByTestId('explorer-data-table');
    const titleHeader = screen.getByRole('columnheader', { name: /Title/i });
    expect(titleHeader).toHaveAttribute('aria-sort', 'none');

    // Click to sort ascending
    await act(async () => {
      fireEvent.click(titleHeader);
    });
    expect(titleHeader).toHaveAttribute('aria-sort', 'ascending');

    // Click again for descending
    await act(async () => {
      fireEvent.click(titleHeader);
    });
    expect(titleHeader).toHaveAttribute('aria-sort', 'descending');
  });

  it('opens JobDetailPanel on row click and displays verified evidence & confidence', async () => {
    let currentSearch = '';
    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer']}>
        <LocationTracker onLocationChange={(s) => (currentSearch = s)} />
        <JobsPage />
      </MemoryRouter>
    );

    await screen.findByTestId('explorer-data-table');
    const rows = screen.getAllByTestId('table-row');
    fireEvent.click(rows[0]);

    // Check URL updated with job=101
    await waitFor(() => {
      expect(currentSearch).toContain('job=101');
    });

    // Check panel opened
    const panel = await screen.findByTestId('job-detail-panel');
    expect(panel).toBeInTheDocument();
    expect(within(panel).getByText('Job #101')).toBeInTheDocument();
    expect(within(panel).getByText('Python Backend Engineer')).toBeInTheDocument();

    // Check facts table with confidence
    expect(within(panel).getByText(/95% conf/i)).toBeInTheDocument();

    // Check Open original link
    const originalLink = within(panel).getByTestId('job-panel-original-link');
    expect(originalLink).toHaveAttribute('href', 'https://example.com/job/101');

    // Check closing panel
    const closeBtn = within(panel).getByTestId('job-panel-close-btn');
    fireEvent.click(closeBtn);
    await waitFor(() => {
      expect(currentSearch).not.toContain('job=101');
    });
  });

  it('performs optimistic save / unsave with rollback on error', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer']}>
        <JobsPage />
      </MemoryRouter>
    );

    await screen.findByTestId('explorer-data-table');

    // Job 101 is already saved in mockSavedJobs (so star is ★)
    await waitFor(() => {
      expect(screen.getByTestId('save-btn-101')).toHaveTextContent('★');
    });

    // Click to unsave 101
    fireEvent.click(screen.getByTestId('save-btn-101'));
    // Optimistic update: changes to ☆
    await waitFor(() => {
      expect(screen.getByTestId('save-btn-101')).toHaveTextContent('☆');
    });

    await waitFor(() => {
      expect(savedDeleteCalls).toContain(101);
    });

    // Now test rollback on failure
    server.use(
      http.post('/api/saved/102', () => {
        return new HttpResponse(null, { status: 500 });
      })
    );

    const starBtn102 = screen.getByTestId('save-btn-102');
    expect(starBtn102).toHaveTextContent('☆');

    fireEvent.click(starBtn102);

    // After failure, rolls back to ☆ and shows error
    await waitFor(() => {
      expect(screen.getByTestId('save-btn-102')).toHaveTextContent('☆');
    });
    expect(await screen.findByText(/Failed to save job #102/i)).toBeInTheDocument();
  });

  it('displays saved jobs on /jobs?tab=saved and allows unsaving', async () => {
    render(
      <MemoryRouter initialEntries={['/jobs?tab=saved']}>
        <JobsPage />
      </MemoryRouter>
    );

    // Heading for saved tab
    const heading = await screen.findByTestId('jobs-heading');
    expect(heading).toHaveTextContent('Saved Jobs');

    // Saved data table
    const savedTable = await screen.findByTestId('saved-data-table');
    expect(savedTable).toBeInTheDocument();
    expect(within(savedTable).getByText('Python Backend Engineer')).toBeInTheDocument();

    // Click Unsave button
    const unsaveBtn = screen.getByTestId('unsave-btn-101');
    fireEvent.click(unsaveBtn);

    await waitFor(() => {
      expect(savedDeleteCalls).toContain(101);
    });

    // Item removed from table -> Empty state shown
    const emptyState = await screen.findByTestId('empty-saved-jobs');
    expect(emptyState).toBeInTheDocument();
    expect(emptyState).toHaveTextContent('No saved jobs');
  });

  it('renders EmptyState when search returns 0 hits', async () => {
    server.use(
      http.get('/api/jobs', () => {
        return HttpResponse.json({
          hits: [],
          total: 0,
          page: 1,
          page_size: 20,
        });
      })
    );

    render(
      <MemoryRouter initialEntries={['/jobs?tab=explorer&q=nonexistent']}>
        <JobsPage />
      </MemoryRouter>
    );

    const emptyState = await screen.findByTestId('empty-explorer-state');
    expect(emptyState).toBeInTheDocument();
    expect(emptyState).toHaveTextContent('No matching jobs found');
  });
});
