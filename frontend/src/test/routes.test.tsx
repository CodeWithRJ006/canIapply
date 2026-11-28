import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HomePage } from '../pages/HomePage';
import { JobsPage } from '../pages/JobsPage';
import { EvalsPage } from '../pages/EvalsPage';

const createWrapper = () => {
  const queryClient = new QueryClient();
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
};

describe('Route Headings', () => {
  it('renders HomePage with h1', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<HomePage />} />
        </Routes>
      </MemoryRouter>,
      { wrapper: createWrapper() }
    );
    const heading = screen.getByTestId('home-heading');
    expect(heading).toBeInTheDocument();
    expect(heading.tagName).toBe('H1');
    expect(heading).toHaveTextContent('CanIApply');
  });

  it('renders JobsPage with h1', () => {
    render(
      <MemoryRouter initialEntries={['/jobs']}>
        <Routes>
          <Route path="/jobs" element={<JobsPage />} />
        </Routes>
      </MemoryRouter>,
      { wrapper: createWrapper() }
    );
    const heading = screen.getByTestId('jobs-heading');
    expect(heading).toBeInTheDocument();
    expect(heading.tagName).toBe('H1');
    expect(heading).toHaveTextContent('Jobs');
  });

  it('renders EvalsPage with h1', () => {
    render(
      <MemoryRouter initialEntries={['/evals']}>
        <Routes>
          <Route path="/evals" element={<EvalsPage />} />
        </Routes>
      </MemoryRouter>,
      { wrapper: createWrapper() }
    );
    const heading = screen.getByTestId('evals-heading');
    expect(heading).toBeInTheDocument();
    expect(heading.tagName).toBe('H1');
    expect(heading).toHaveTextContent('Evaluations');
  });
});
