import React from 'react';
import { BrowserRouter, Routes, Route, NavLink, Link } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HomePage } from './pages/HomePage';
import { JobsPage } from './pages/JobsPage';
import { EvalsPage } from './pages/EvalsPage';
import { ChatPage } from './pages/ChatPage';
import { IndexPage } from './pages/IndexPage';
import { ResumeProvider } from './context/ResumeContext';
import { ThemeToggle } from './components/ThemeToggle';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <ResumeProvider>
        <BrowserRouter>
          <div className="min-h-screen flex flex-col bg-bg text-ink">
            {/* Top Bar Shell */}
            <header className="border-b border-rule bg-surface sticky top-0 z-20">
              <div className="max-w-shell mx-auto px-4 sm:px-6 lg:px-8 h-14 flex items-center justify-between">
                <div className="flex items-center gap-6 sm:gap-8">
                  <Link
                    to="/"
                    className="font-mono text-base font-semibold tracking-tight text-ink hover:opacity-80 transition-opacity focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded-sm"
                  >
                    CanIApply
                  </Link>
                  <nav className="flex items-center gap-1 sm:gap-2 text-sm" aria-label="Main Navigation">
                    <NavLink
                      to="/"
                      data-testid="nav-home"
                      end
                      className={({ isActive }) =>
                        `px-3 py-1.5 text-xs font-mono uppercase tracking-wider rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isActive
                            ? 'border-accent text-accent font-medium bg-accent/5'
                            : 'border-transparent text-muted hover:text-ink hover:border-rule'
                        }`
                      }
                    >
                      Check
                    </NavLink>
                    <NavLink
                      to="/jobs"
                      data-testid="nav-jobs"
                      className={({ isActive }) =>
                        `px-3 py-1.5 text-xs font-mono uppercase tracking-wider rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isActive
                            ? 'border-accent text-accent font-medium bg-accent/5'
                            : 'border-transparent text-muted hover:text-ink hover:border-rule'
                        }`
                      }
                    >
                      Jobs
                    </NavLink>
                    <NavLink
                      to="/evals"
                      data-testid="nav-evals"
                      className={({ isActive }) =>
                        `px-3 py-1.5 text-xs font-mono uppercase tracking-wider rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isActive
                            ? 'border-accent text-accent font-medium bg-accent/5'
                            : 'border-transparent text-muted hover:text-ink hover:border-rule'
                        }`
                      }
                    >
                      Evals
                    </NavLink>
                    <NavLink
                      to="/chat"
                      data-testid="nav-chat"
                      className={({ isActive }) =>
                        `px-3 py-1.5 text-xs font-mono uppercase tracking-wider rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isActive
                            ? 'border-accent text-accent font-medium bg-accent/5'
                            : 'border-transparent text-muted hover:text-ink hover:border-rule'
                        }`
                      }
                    >
                      Chat
                    </NavLink>
                    <NavLink
                      to="/index"
                      data-testid="nav-index"
                      className={({ isActive }) =>
                        `px-3 py-1.5 text-xs font-mono uppercase tracking-wider rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isActive
                            ? 'border-accent text-accent font-medium bg-accent/5'
                            : 'border-transparent text-muted hover:text-ink hover:border-rule'
                        }`
                      }
                    >
                      Index
                    </NavLink>
                  </nav>
                </div>
                <div className="flex items-center gap-3">
                  <ThemeToggle />
                </div>
              </div>
            </header>

            {/* Main Content Area */}
            <div className="flex-1 max-w-shell w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
              <Routes>
                <Route path="/" element={<HomePage />} />
                <Route path="/jobs" element={<JobsPage />} />
                <Route path="/evals" element={<EvalsPage />} />
                <Route path="/chat" element={<ChatPage />} />
                <Route path="/index" element={<IndexPage />} />
              </Routes>
            </div>

            {/* Footer Shell */}
            <footer className="border-t border-rule bg-surface py-4 mt-auto">
              <div className="max-w-shell mx-auto px-4 sm:px-6 lg:px-8">
                <p className="text-xs text-muted leading-relaxed font-sans">
                  Resume text is sent to the LLM provider to produce this result. It is kept in this
                  tab only and is never stored by us (we keep a hash). Do not paste sensitive data.
                </p>
              </div>
            </footer>
          </div>
        </BrowserRouter>
      </ResumeProvider>
    </QueryClientProvider>
  );
};
