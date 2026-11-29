import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { ChatPage } from '../pages/ChatPage';
import { ResumeProvider } from '../context/ResumeContext';
import type { ChatResponse, ChatPreferencesResponse, SamplesResponse, JobDetailOut } from '../api/client';

const mockSamples: SamplesResponse = {
  posting: 'Sample Posting for Backend Engineer at TechCorp in Bengaluru.',
  resume: 'Sample Resume: John Doe, graduated 2024 with Computer Science degree in Bengaluru. Skills: Python, FastAPI.',
  sample_posting: 'Sample Posting for Backend Engineer at TechCorp in Bengaluru.',
  sample_resume: 'Sample Resume: John Doe, graduated 2024 with Computer Science degree in Bengaluru. Skills: Python, FastAPI.',
};

const mockPreferences: ChatPreferencesResponse = {
  preferences: {
    city: 'Bengaluru',
    remote: false,
  },
};

const mockChatResponse: ChatResponse = {
  reply: {
    message: 'I found 2 relevant roles in Bengaluru matching your background.',
    cited_job_ids: [101, 102],
  },
  steps: [
    {
      tool: 'search_jobs',
      args: { query: 'backend', city: 'Bengaluru' },
      result_summary: 'Found 2 open jobs matching query in Bengaluru.',
      latency_ms: 145,
      error: null,
    },
    {
      tool: 'check_fit',
      args: { job_id: 101 },
      result_summary: 'Eligible: location and grad year match. 3/3 skills evidenced.',
      latency_ms: 210,
      error: null,
    },
  ],
  preferences: {
    city: 'Bengaluru',
    remote: false,
    employment_type: 'full_time',
  },
};

const mockJobDetail: JobDetailOut = {
  id: 101,
  title: 'Senior Backend Engineer',
  company: 'TechCorp',
  location_raw: 'Bengaluru, India',
  url: 'https://example.com/job/101',
  description_text: 'Looking for a Senior Backend Engineer in Bengaluru.',
  posted_at: '2026-11-20T10:00:00Z',
  status: 'open',
  facts: {
    city: 'Bengaluru',
    country: 'India',
    is_remote: false,
    employment_type: 'full_time',
    grad_year_min: 2020,
    grad_year_max: 2025,
    degree_requirements: ['Computer Science'],
    stipend_text: null,
    confidence: { city: 0.95 },
    evidence_failures: {},
  },
  evidence: {},
};

let capturedChatRequest: unknown = null;
let deletedPreferenceKey: string | null = null;

const server = setupServer(
  http.get('/api/samples', () => HttpResponse.json(mockSamples)),
  http.get('/api/chat/preferences', () => HttpResponse.json(mockPreferences)),
  http.delete('/api/chat/preferences/:key', ({ params }) => {
    deletedPreferenceKey = params.key as string;
    return HttpResponse.json({
      preferences: {
        remote: false,
      },
    });
  }),
  http.post('/api/chat', async ({ request }) => {
    capturedChatRequest = await request.json();
    return HttpResponse.json(mockChatResponse);
  }),
  http.get('/api/jobs/:id', () => HttpResponse.json(mockJobDetail)),
  http.get('/api/saved', () => HttpResponse.json([]))
);

beforeAll(() => server.listen());
afterEach(() => {
  server.resetHandlers();
  capturedChatRequest = null;
  deletedPreferenceKey = null;
  localStorage.clear();
  sessionStorage.clear();
});
afterAll(() => server.close());

describe('ChatPage', () => {
  it('renders initial empty state, instructions, and missing resume banner', async () => {
    render(
      <MemoryRouter>
        <ResumeProvider>
          <ChatPage />
        </ResumeProvider>
      </MemoryRouter>
    );

    expect(screen.getByTestId('chat-page')).toBeInTheDocument();
    expect(screen.getByTestId('resume-missing-banner')).toBeInTheDocument();
    expect(screen.getByTestId('chat-empty-state')).toBeInTheDocument();
    expect(screen.getByTestId('chat-input')).toBeInTheDocument();

    // Preferences should load on mount
    await waitFor(() => {
      expect(screen.getByTestId('preference-chip-city')).toBeInTheDocument();
      expect(screen.getByTestId('preference-chip-remote')).toBeInTheDocument();
    });
  });

  it('loads sample resume on clicking load sample button', async () => {
    render(
      <MemoryRouter>
        <ResumeProvider>
          <ChatPage />
        </ResumeProvider>
      </MemoryRouter>
    );

    const loadBtn = screen.getByTestId('load-sample-resume-btn');
    fireEvent.click(loadBtn);

    await waitFor(() => {
      expect(screen.getByTestId('resume-loaded-banner')).toBeInTheDocument();
    });
    expect(screen.queryByTestId('resume-missing-banner')).not.toBeInTheDocument();

    // Verify Rule 14: Never store raw resume text in localStorage or sessionStorage
    expect(localStorage.getItem('resume')).toBeNull();
    expect(localStorage.getItem('resume_text')).toBeNull();
    expect(sessionStorage.getItem('resume')).toBeNull();
    expect(sessionStorage.getItem('resume_text')).toBeNull();
    expect(Object.keys(localStorage).length).toBe(0);
    expect(Object.keys(sessionStorage).length).toBe(0);
  });

  it('sends message on Enter, updates steps rail, and displays cited job links', async () => {
    render(
      <MemoryRouter>
        <ResumeProvider>
          <ChatPage />
        </ResumeProvider>
      </MemoryRouter>
    );

    // First load sample resume so it is sent with chat
    fireEvent.click(screen.getByTestId('load-sample-resume-btn'));
    await waitFor(() => {
      expect(screen.getByTestId('resume-loaded-banner')).toBeInTheDocument();
    });

    const input = screen.getByTestId('chat-input') as HTMLTextAreaElement;
    fireEvent.change(input, { target: { value: 'Find backend roles in Bengaluru' } });

    // Press Enter to send
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: false });

    // Verify assistant reply renders
    await waitFor(() => {
      expect(screen.getByTestId('chat-message-assistant')).toBeInTheDocument();
    });

    expect(screen.getByText(/I found 2 relevant roles in Bengaluru/i)).toBeInTheDocument();

    // Verify captured request payload
    expect(capturedChatRequest).toMatchObject({
      message: 'Find backend roles in Bengaluru',
      resume_text: mockSamples.resume,
    });

    // Verify steps rail renders tool names, latency, args, and result summary
    expect(screen.getByTestId('agent-steps-list')).toBeInTheDocument();
    expect(screen.getByText('search_jobs')).toBeInTheDocument();
    expect(screen.getByText('145ms')).toBeInTheDocument();
    expect(screen.getByText('check_fit')).toBeInTheDocument();
    expect(screen.getByText('210ms')).toBeInTheDocument();

    // Verify cited job links render
    const citedLinks = screen.getAllByTestId('cited-job-link');
    expect(citedLinks.length).toBe(2);
    expect(screen.getByText('Job #101')).toBeInTheDocument();
    expect(screen.getByText('Job #102')).toBeInTheDocument();

    // Verify new preference chip from response is added
    await waitFor(() => {
      expect(screen.getByTestId('preference-chip-employment_type')).toBeInTheDocument();
    });
  });

  it('opens job detail panel when cited job link is clicked', async () => {
    render(
      <MemoryRouter>
        <ResumeProvider>
          <ChatPage />
        </ResumeProvider>
      </MemoryRouter>
    );

    const input = screen.getByTestId('chat-input');
    fireEvent.change(input, { target: { value: 'Find jobs' } });
    fireEvent.click(screen.getByTestId('chat-send-btn'));

    await waitFor(() => {
      expect(screen.getAllByTestId('cited-job-link').length).toBeGreaterThan(0);
    });

    // Click cited job link for job 101
    const firstCited = screen.getAllByTestId('cited-job-link')[0];
    fireEvent.click(firstCited);

    // Verify JobDetailPanel opens
    await waitFor(() => {
      expect(screen.getByTestId('chat-job-detail-panel')).toBeInTheDocument();
      expect(screen.getByText('Senior Backend Engineer')).toBeInTheDocument();
    });
  });

  it('removes remembered preference when remove button is clicked', async () => {
    render(
      <MemoryRouter>
        <ResumeProvider>
          <ChatPage />
        </ResumeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('preference-chip-city')).toBeInTheDocument();
    });

    const removeCityBtn = screen.getByTestId('remove-preference-city');
    fireEvent.click(removeCityBtn);

    await waitFor(() => {
      expect(deletedPreferenceKey).toBe('city');
      expect(screen.queryByTestId('preference-chip-city')).not.toBeInTheDocument();
      expect(screen.getByTestId('preference-chip-remote')).toBeInTheDocument();
    });
  });
});
