import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { IndexPage } from '../pages/IndexPage';
import type { IndexStatusOut } from '../api/client';

const mockIndexStatus: IndexStatusOut = {
  totals: {
    open_jobs: 1420,
    with_facts: 1380,
    with_embeddings: 1350,
  },
  runs: [
    {
      id: 42,
      started_at: '2026-11-29T18:00:00Z',
      finished_at: '2026-11-29T18:04:12Z',
      companies_ok: 25,
      companies_failed: 1,
      jobs_new: 14,
      jobs_updated: 8,
      jobs_expired: 2,
      errors: {
        Uber: 'HTTP 429 Too Many Requests',
      },
    },
    {
      id: 41,
      started_at: '2026-11-28T18:00:00Z',
      finished_at: '2026-11-28T18:03:45Z',
      companies_ok: 26,
      companies_failed: 0,
      jobs_new: 30,
      jobs_updated: 5,
      jobs_expired: 0,
      errors: null,
    },
  ],
};

let statusFetchCount = 0;

const server = setupServer(
  http.get('/api/index/status', () => {
    statusFetchCount++;
    return HttpResponse.json(mockIndexStatus);
  })
);

beforeAll(() => server.listen());
afterEach(() => {
  server.resetHandlers();
  statusFetchCount = 0;
});
afterAll(() => server.close());

describe('IndexPage', () => {
  it('renders totals cards and ingest runs table', async () => {
    render(
      <MemoryRouter>
        <IndexPage />
      </MemoryRouter>
    );

    expect(screen.getByTestId('index-page')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByTestId('stat-open-jobs')).toBeInTheDocument();
    });

    // Check totals
    expect(screen.getByText('1,420')).toBeInTheDocument();
    expect(screen.getByText('1,380')).toBeInTheDocument();
    expect(screen.getByText('1,350')).toBeInTheDocument();

    // Check table rows
    expect(screen.getByTestId('ingest-runs-table')).toBeInTheDocument();
    expect(screen.getByTestId('ingest-run-row-42')).toBeInTheDocument();
    expect(screen.getByTestId('ingest-run-row-41')).toBeInTheDocument();

    // Run 42 has failed company
    expect(screen.getByText('25 ok')).toBeInTheDocument();
    expect(screen.getByText('1 failed')).toBeInTheDocument();

    // Run 41 has completed ok
    expect(screen.getByText('Completed ok')).toBeInTheDocument();
  });

  it('toggles error details on clicking view errors', async () => {
    render(
      <MemoryRouter>
        <IndexPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('toggle-errors-42')).toBeInTheDocument();
    });

    expect(screen.queryByTestId('ingest-run-errors-42')).not.toBeInTheDocument();

    // Click to view errors
    fireEvent.click(screen.getByTestId('toggle-errors-42'));
    expect(screen.getByTestId('ingest-run-errors-42')).toBeInTheDocument();
    expect(screen.getByText(/HTTP 429 Too Many Requests/)).toBeInTheDocument();

    // Click again to hide
    fireEvent.click(screen.getByTestId('toggle-errors-42'));
    expect(screen.queryByTestId('ingest-run-errors-42')).not.toBeInTheDocument();
  });

  it('refreshes index status on clicking refresh button', async () => {
    render(
      <MemoryRouter>
        <IndexPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('stat-open-jobs')).toBeInTheDocument();
    });
    expect(statusFetchCount).toBe(1);

    const refreshBtn = screen.getByTestId('refresh-index-btn');
    fireEvent.click(refreshBtn);

    await waitFor(() => {
      expect(statusFetchCount).toBe(2);
    });
  });

  it('displays error banner when status endpoint fails', async () => {
    server.use(
      http.get('/api/index/status', () => {
        return new HttpResponse(null, { status: 500, statusText: 'Internal Server Error' });
      })
    );

    render(
      <MemoryRouter>
        <IndexPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });
  });
});
