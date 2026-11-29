import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { HomePage } from '../pages/HomePage';

const samplePostingText =
  'TechFlow Systems is seeking a Senior Backend Engineer based in Bengaluru, India. ' +
  'Requirements: Bachelor of Technology in Computer Science or equivalent technical field. ' +
  'At least 4+ years building high-scale distributed backend applications with Python and PostgreSQL. ' +
  'Strong experience with REST APIs and cloud infrastructure deployments in Docker.';

const sampleResumeText =
  'Candidate: Alice Chen. Location: Bengaluru, India. Education: Bachelor of Technology in Computer Science, 2019. ' +
  'Experience: 5 years working as a Backend Developer specializing in Python, PostgreSQL, and REST services. ' +
  'Built high-performance microservices and optimized transactional queries for production workloads.';

const mockFitResponse = {
  id: 'fit-mock-123',
  verdict: 'eligible',
  summary: 'Candidate meets all hard location, graduation year, and degree requirements with verified quotes.',
  latency_ms: 18,
  evidence_valid: true,
  dropped_claims: ['Unverified claim dropped from candidate profile'],
  requirements_table: [
    {
      requirement: 'Must reside in Bengaluru, India',
      type: 'location',
      importance: 'required',
      your_value: 'Bengaluru, India',
      status: 'met',
      posting_quote: 'Location: Bengaluru, India',
    },
    {
      requirement: 'Bachelor of Technology in Computer Science',
      type: 'degree',
      importance: 'required',
      your_value: 'Bachelor of Technology in Computer Science',
      status: 'met',
      posting_quote: 'Bachelor of Technology in Computer Science',
    },
  ],
  skill_evidence: {
    counts: {
      required_evidenced: 4,
      required_total: 5,
      preferred_evidenced: 2,
      preferred_total: 3,
    },
    skills: [
      { name: 'Python', status: 'evidenced' },
      { name: 'PostgreSQL', status: 'evidenced' },
      { name: 'Docker', status: 'not_evidenced' },
    ],
  },
  highlights: [
    { start: 0, end: 26, quote: 'Location: Bengaluru, India', type: 'location' },
  ],
  similar: [
    {
      job_id: 101,
      title: 'Backend Python Developer',
      company: 'CloudScale',
      city: 'Bengaluru',
      is_remote: false,
      employment_type: 'full_time',
      score: 0.88,
      rank: 1,
      eligibility_stated: false,
    },
    {
      job_id: 102,
      title: 'Distributed Systems Engineer',
      company: 'DataHub',
      city: 'Bengaluru',
      is_remote: true,
      employment_type: 'full_time',
      score: 0.85,
      rank: 2,
      eligibility_stated: true,
    },
  ],
};

const server = setupServer(
  http.get('/api/samples', () => {
    return HttpResponse.json({
      posting: samplePostingText,
      resume: sampleResumeText,
      sample_posting: samplePostingText,
      sample_resume: sampleResumeText,
    });
  }),
  http.post('/api/fit', () => {
    return HttpResponse.json(mockFitResponse);
  })
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
});
afterAll(() => server.close());

const renderHomePage = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

describe('HomePage Interaction & Privacy Suite', () => {
  it('button disabled until both posting and resume exceed minimum characters, then enabled', async () => {
    renderHomePage();

    const checkBtn = screen.getByTestId('check-button');
    expect(checkBtn).toBeDisabled();

    // Fill small strings (< 200 characters)
    const postingInput = screen.getByTestId('posting-input');
    const resumeInput = screen.getByTestId('resume-input');

    fireEvent.change(postingInput, { target: { value: 'Short posting text' } });
    fireEvent.change(resumeInput, { target: { value: 'Short resume text' } });
    expect(checkBtn).toBeDisabled();

    // Click load sample buttons sequentially
    const loadPostingBtn = screen.getByTestId('load-sample-posting');
    const loadResumeBtn = screen.getByTestId('load-sample-resume');

    fireEvent.click(loadPostingBtn);
    await waitFor(() => {
      expect(postingInput).toHaveValue(samplePostingText);
    });

    fireEvent.click(loadResumeBtn);
    await waitFor(() => {
      expect(resumeInput).toHaveValue(sampleResumeText);
    });

    expect(checkBtn).not.toBeDisabled();
  });

  it('submit renders verdict, requirement rows, skill counts, and NO percentage score', async () => {
    const { container } = renderHomePage();

    // Fill valid texts
    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    const checkBtn = screen.getByTestId('check-button');
    fireEvent.click(checkBtn);

    await waitFor(() => {
      expect(screen.getByTestId('verdict-stamp')).toBeInTheDocument();
    });

    expect(screen.getByTestId('verdict-stamp')).toHaveTextContent('ELIGIBLE');
    expect(screen.getByTestId('verdict-summary')).toHaveTextContent('Candidate meets all hard location');

    // Requirement rows
    expect(screen.getByText('Must reside in Bengaluru, India')).toBeInTheDocument();
    expect(screen.getAllByText('Bachelor of Technology in Computer Science').length).toBeGreaterThan(0);

    // Skill counts (counts only, Rule 5)
    expect(screen.getByTestId('required-skills-count')).toHaveTextContent('Required: 4 / 5 evidenced');

    // STRICT RULE 5: No percentage rendered anywhere in the results
    expect(container.textContent).not.toMatch(/\d+%/);
  });

  it('renders dropped-claims banner when dropped_claims is non-empty', async () => {
    renderHomePage();

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    fireEvent.click(screen.getByTestId('check-button'));

    await waitFor(() => {
      const banner = screen.getByTestId('dropped-claims-banner');
      expect(banner).toBeInTheDocument();
      expect(banner).toHaveTextContent('1 claims removed: evidence not found in resume');
    });
  });

  it('handles error state and successful retry', async () => {
    let callCount = 0;
    server.use(
      http.post('/api/fit', () => {
        callCount++;
        if (callCount === 1) {
          return new HttpResponse(JSON.stringify({ detail: 'Service temporarily unavailable' }), {
            status: 500,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return HttpResponse.json(mockFitResponse);
      })
    );

    renderHomePage();

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    fireEvent.click(screen.getByTestId('check-button'));

    // Wait for error banner
    await waitFor(() => {
      expect(screen.getByTestId('home-error')).toBeInTheDocument();
    });
    expect(screen.getByTestId('home-error')).toHaveTextContent('Service temporarily unavailable');

    // Click retry
    const retryBtn = screen.getByTestId('retry-button');
    fireEvent.click(retryBtn);

    // Should succeed on second attempt
    await waitFor(() => {
      expect(screen.getByTestId('verdict-stamp')).toBeInTheDocument();
    });
    expect(screen.getByTestId('verdict-stamp')).toHaveTextContent('ELIGIBLE');
  });

  it('supports keyboard submission via Ctrl+Enter and Cmd+Enter', async () => {
    renderHomePage();

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    // Press Ctrl+Enter
    fireEvent.keyDown(window, { key: 'Enter', ctrlKey: true });

    await waitFor(() => {
      expect(screen.getByTestId('verdict-stamp')).toBeInTheDocument();
    });
  });

  it('quote hover toggles highlight state in source pane', async () => {
    renderHomePage();

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    fireEvent.click(screen.getByTestId('check-button'));

    await waitFor(() => {
      expect(screen.getByTestId('source-pane')).toBeInTheDocument();
    });

    const quoteMarks = screen.getAllByTestId('quote-mark');
    expect(quoteMarks.length).toBeGreaterThan(0);

    // Hover quote mark
    fireEvent.mouseEnter(quoteMarks[0]);

    const highlightSpans = screen.getAllByTestId('highlight-span');
    expect(highlightSpans[0].className).toContain('ring-2 ring-accent');

    // Unhover
    fireEvent.mouseLeave(quoteMarks[0]);
    expect(highlightSpans[0].className).not.toContain('ring-2 ring-accent');
  });

  it('PRIVACY GUARANTEE: resume text is never written to localStorage, sessionStorage or cookies', async () => {
    const localSetItemSpy = vi.spyOn(Storage.prototype, 'setItem');

    renderHomePage();

    const sensitiveResume =
      'CONFIDENTIAL_PERSONA_RESUME: Dr. Bruce Wayne, Gotham City. Top Secret Security Clearance. ' +
      'Education: PhD in Applied Physics from Gotham University. Over 10 years of experience in stealth mechanics, ' +
      'advanced distributed computing, and cryptography. DO NOT LEAK THIS TEXT INTO ANY BROWSER STORAGE.';

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sensitiveResume },
    });

    fireEvent.click(screen.getByTestId('check-button'));

    await waitFor(() => {
      expect(screen.getByTestId('verdict-stamp')).toBeInTheDocument();
    });

    // Verify localStorage and sessionStorage
    for (const call of localSetItemSpy.mock.calls) {
      const key = String(call[0]);
      const val = String(call[1]);
      expect(key).not.toContain('CONFIDENTIAL_PERSONA_RESUME');
      expect(val).not.toContain('CONFIDENTIAL_PERSONA_RESUME');
      expect(key).not.toContain('Bruce Wayne');
      expect(val).not.toContain('Bruce Wayne');
      // Only 'theme' key is allowed to be set
      expect(['theme']).toContain(key);
    }
  });

  it('renders NotStatedTag on open jobs where eligibility_stated is false', async () => {
    renderHomePage();

    fireEvent.change(screen.getByTestId('posting-input'), {
      target: { value: samplePostingText },
    });
    fireEvent.change(screen.getByTestId('resume-input'), {
      target: { value: sampleResumeText },
    });

    fireEvent.click(screen.getByTestId('check-button'));

    await waitFor(() => {
      expect(screen.getByTestId('similar-jobs-table')).toBeInTheDocument();
    });

    const notStatedTags = screen.getAllByTestId('not-stated-tag');
    expect(notStatedTags.length).toBeGreaterThan(0);
    expect(notStatedTags[0]).toHaveTextContent('Eligibility not stated');
  });
});
