import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Button } from '../components/Button';
import { JobDetailPanel } from '../components/JobDetailPanel';
import { ErrorBanner } from '../components/ErrorBanner';
import { useResume } from '../context/ResumeContext';
import {
  sendChatMessage,
  fetchChatPreferences,
  deleteChatPreference,
  type StepOut,
} from '../api/client';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citedJobIds?: number[];
  steps?: StepOut[];
  timestamp: string;
}

export const ChatPage: React.FC = () => {
  const { resumeText, loadSampleResume, isResumeLoading } = useResume();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isPending, setIsPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preferences, setPreferences] = useState<Record<string, unknown>>({});
  const [activeSteps, setActiveSteps] = useState<StepOut[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Load preferences on mount
  useEffect(() => {
    fetchChatPreferences()
      .then((res) => setPreferences(res.preferences || {}))
      .catch(() => {});
  }, []);

  // Auto-scroll to bottom
  useEffect(() => {
    if (typeof messagesEndRef.current?.scrollIntoView === 'function') {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, isPending]);

  // Remove preference handler
  const handleRemovePreference = async (key: string) => {
    try {
      const res = await deleteChatPreference(key);
      setPreferences(res.preferences || {});
    } catch {
      setError(`Failed to remove preference: ${key}`);
    }
  };

  // Send message handler
  const handleSend = useCallback(async () => {
    const trimmed = inputValue.trim();
    if (!trimmed || isPending) return;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: trimmed,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputValue('');
    setIsPending(true);
    setError(null);

    try {
      const response = await sendChatMessage(trimmed, resumeText);
      const assistantMsg: ChatMessage = {
        id: `assistant-${Date.now()}`,
        role: 'assistant',
        content: response.reply.message,
        citedJobIds: response.reply.cited_job_ids,
        steps: response.steps,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };

      setMessages((prev) => [...prev, assistantMsg]);
      setActiveSteps(response.steps || []);
      setPreferences(response.preferences || {});
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to send message';
      setError(msg);
    } finally {
      setIsPending(false);
      textareaRef.current?.focus();
    }
  }, [inputValue, isPending, resumeText]);

  // Handle Enter to send, Shift+Enter for newline
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  const prefEntries = Object.entries(preferences);

  return (
    <div className="flex flex-col h-[calc(100vh-8.5rem)] min-h-[500px]" data-testid="chat-page">
      {/* Resume Status Banner */}
      {!resumeText || !resumeText.trim() ? (
        <div
          data-testid="resume-missing-banner"
          className="mb-4 p-3 bg-surface border border-bad/30 rounded-[4px] flex items-center justify-between gap-4 text-xs font-sans text-muted"
        >
          <div className="flex items-center gap-2">
            <span className="font-mono uppercase font-bold text-bad">Notice</span>
            <span>
              No resume loaded. Resume text is kept in browser memory and sent with queries to check fit.
            </span>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            data-testid="load-sample-resume-btn"
            onClick={() => void loadSampleResume()}
            disabled={isResumeLoading}
          >
            {isResumeLoading ? 'Loading...' : 'Load Sample Resume'}
          </Button>
        </div>
      ) : (
        <div
          data-testid="resume-loaded-banner"
          className="mb-3 px-3 py-1.5 bg-surface border border-rule rounded-[4px] flex items-center justify-between text-xs font-mono text-muted"
        >
          <span className="text-ok font-medium">● Resume active in memory</span>
          <span>{resumeText.length.toLocaleString()} characters</span>
        </div>
      )}

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} onRetry={() => void handleSend()} />
        </div>
      )}

      {/* Main Grid: Chat Pane (Left/Center) + Right Rail (Preferences & Steps) */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-6 min-h-0">
        {/* Left/Center: Conversation Pane */}
        <section
          aria-label="Conversation"
          className="lg:col-span-8 flex flex-col bg-surface border border-rule rounded-[4px] min-h-0 overflow-hidden"
        >
          {/* Messages Scroll Area */}
          <div
            className="flex-1 p-4 overflow-y-auto space-y-4"
            data-testid="chat-messages-container"
            role="log"
            aria-live="polite"
          >
            {messages.length === 0 ? (
              <div
                data-testid="chat-empty-state"
                className="h-full flex flex-col items-center justify-center text-center p-8 text-muted"
              >
                <div className="font-mono text-xs uppercase tracking-wider text-ink font-semibold mb-2">
                  Job Search & Fit Assistant
                </div>
                <p className="text-xs max-w-md font-sans leading-relaxed">
                  Search across Greenhouse and Lever jobs, check strict eligibility against your
                  resume, and set location or remote preferences.
                </p>
                <div className="mt-4 flex flex-wrap gap-2 justify-center">
                  <button
                    type="button"
                    onClick={() => {
                      setInputValue('Find backend roles in Bengaluru');
                      textareaRef.current?.focus();
                    }}
                    className="text-xs font-mono border border-rule px-2.5 py-1 rounded-[4px] hover:border-accent hover:text-accent transition-colors"
                  >
                    "Find backend roles in Bengaluru"
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setInputValue('What are my active preferences?');
                      textareaRef.current?.focus();
                    }}
                    className="text-xs font-mono border border-rule px-2.5 py-1 rounded-[4px] hover:border-accent hover:text-accent transition-colors"
                  >
                    "What are my active preferences?"
                  </button>
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  data-testid={`chat-message-${msg.role}`}
                  className={`flex flex-col ${
                    msg.role === 'user' ? 'items-end' : 'items-start'
                  }`}
                >
                  <div className="flex items-center gap-2 mb-1 text-[11px] font-mono text-muted">
                    <span className="font-semibold uppercase text-ink">
                      {msg.role === 'user' ? 'You' : 'Assistant'}
                    </span>
                    <span>{msg.timestamp}</span>
                  </div>

                  <div
                    className={`max-w-[85%] rounded-[4px] p-3 text-xs leading-relaxed font-sans ${
                      msg.role === 'user'
                        ? 'bg-accent/10 border border-accent/20 text-ink'
                        : 'bg-bg border border-rule text-ink'
                    }`}
                  >
                    <div className="whitespace-pre-wrap">{msg.content}</div>

                    {/* Cited Job Badges */}
                    {msg.citedJobIds && msg.citedJobIds.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-rule flex flex-wrap items-center gap-2">
                        <span className="text-[11px] font-mono uppercase text-muted font-medium">
                          Cited Jobs:
                        </span>
                        {msg.citedJobIds.map((jobId) => (
                          <button
                            key={jobId}
                            type="button"
                            data-testid="cited-job-link"
                            data-job-id={jobId}
                            onClick={() => setSelectedJobId(jobId)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-mono font-medium rounded-[4px] border border-accent/30 bg-surface hover:bg-accent/5 hover:border-accent text-accent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                            aria-label={`Open job details for job ${jobId}`}
                          >
                            <span>Job #{jobId}</span>
                            <span aria-hidden="true" className="text-[10px]">→</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {isPending && (
              <div
                data-testid="chat-pending-indicator"
                className="flex items-center gap-2 text-xs font-mono text-muted p-2"
              >
                <span className="inline-block w-2 h-2 rounded-full bg-accent animate-pulse" />
                <span>Agent searching and reasoning...</span>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input Area */}
          <div className="p-3 border-t border-rule bg-surface">
            <div className="flex flex-col gap-2">
              <label htmlFor="chat-message-input" className="sr-only">
                Message agent
              </label>
              <textarea
                id="chat-message-input"
                ref={textareaRef}
                data-testid="chat-input"
                rows={2}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={isPending}
                placeholder="Ask about jobs, check fit, or set preferences... (Enter sends, Shift+Enter for newline)"
                className="w-full resize-none rounded-[4px] border border-rule bg-bg p-2.5 text-xs text-ink font-sans placeholder:text-muted focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent disabled:opacity-50"
              />
              <div className="flex items-center justify-between text-[11px] font-mono text-muted">
                <span>Enter to send · Shift+Enter for newline</span>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  data-testid="chat-send-btn"
                  onClick={() => void handleSend()}
                  disabled={!inputValue.trim() || isPending}
                >
                  {isPending ? 'Sending...' : 'Send'}
                </Button>
              </div>
            </div>
          </div>
        </section>

        {/* Right Rail: Remembered Preferences & Agent Steps */}
        <aside
          aria-label="Agent State and Steps"
          className="lg:col-span-4 flex flex-col gap-4 min-h-0 overflow-y-auto"
        >
          {/* Remembered Preferences */}
          <div
            data-testid="preferences-container"
            className="bg-surface border border-rule rounded-[4px] p-4 flex flex-col gap-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-mono uppercase tracking-wider font-semibold text-ink">
                Remembered Preferences
              </h2>
              <span className="text-[11px] font-mono text-muted">
                {prefEntries.length} active
              </span>
            </div>

            {prefEntries.length === 0 ? (
              <p className="text-xs font-sans text-muted">
                No preferences remembered yet. Say e.g. "Only show Bengaluru jobs" to remember a constraint.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5" data-testid="preferences-chips-list">
                {prefEntries.map(([key, val]) => (
                  <div
                    key={key}
                    data-testid={`preference-chip-${key}`}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[4px] bg-bg border border-rule text-xs font-mono text-ink"
                  >
                    <span className="text-muted">{key}:</span>
                    <span className="font-medium">{String(val)}</span>
                    <button
                      type="button"
                      data-testid={`remove-preference-${key}`}
                      onClick={() => void handleRemovePreference(key)}
                      className="ml-1 text-muted hover:text-bad focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent rounded-[2px]"
                      aria-label={`Remove ${key} preference`}
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Agent Steps */}
          <div
            data-testid="agent-steps-container"
            className="flex-1 bg-surface border border-rule rounded-[4px] p-4 flex flex-col gap-3 min-h-[250px]"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-mono uppercase tracking-wider font-semibold text-ink">
                Agent Steps
              </h2>
              <span className="text-[11px] font-mono text-muted">
                {activeSteps.length} steps
              </span>
            </div>

            {activeSteps.length === 0 ? (
              <p className="text-xs font-sans text-muted">
                Steps taken by the agent during the conversation will appear here (tool invocations, args, results, latency).
              </p>
            ) : (
              <div className="space-y-3 overflow-y-auto" data-testid="agent-steps-list">
                {activeSteps.map((step, idx) => (
                  <div
                    key={idx}
                    data-testid="agent-step-item"
                    className="p-2.5 bg-bg border border-rule rounded-[4px] text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-accent uppercase text-[11px]">
                        {step.tool}
                      </span>
                      <span className="font-mono text-[11px] text-muted">
                        {step.latency_ms}ms
                      </span>
                    </div>

                    {/* Step Args as Formatted JSON */}
                    {step.args && Object.keys(step.args).length > 0 && (
                      <div className="text-[11px]">
                        <span className="text-muted font-mono block mb-0.5">Args:</span>
                        <pre
                          data-testid="step-args-json"
                          className="font-mono text-[11px] bg-surface p-1.5 rounded-[2px] border border-rule overflow-x-auto text-ink max-h-24"
                        >
                          {JSON.stringify(step.args, null, 2)}
                        </pre>
                      </div>
                    )}

                    {/* Result Summary */}
                    <div className="text-xs font-sans text-ink leading-relaxed">
                      <span className="text-muted font-mono text-[11px] mr-1">Result:</span>
                      {step.result_summary}
                    </div>

                    {/* Error Banner if Step Had Error */}
                    {step.error && (
                      <div
                        data-testid="step-error-badge"
                        className="p-1 px-1.5 bg-bad/10 border border-bad/30 text-bad font-mono text-[11px] rounded-[2px]"
                      >
                        Error: {step.error}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Job Details Side Panel from Phase 12 */}
      {selectedJobId !== null && (
        <JobDetailPanel
          jobId={selectedJobId}
          onClose={() => setSelectedJobId(null)}
          data-testid="chat-job-detail-panel"
        />
      )}
    </div>
  );
};
