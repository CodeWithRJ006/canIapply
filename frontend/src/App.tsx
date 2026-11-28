import React from 'react';
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HomePage } from './pages/HomePage';
import { JobsPage } from './pages/JobsPage';
import { EvalsPage } from './pages/EvalsPage';

const queryClient = new QueryClient();

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <header className="border-b px-6 py-4 flex items-center justify-between">
          <div className="font-bold text-xl">CanIApply</div>
          <nav className="flex gap-4">
            <Link to="/" data-testid="nav-home" className="hover:underline">
              Home
            </Link>
            <Link to="/jobs" data-testid="nav-jobs" className="hover:underline">
              Jobs
            </Link>
            <Link to="/evals" data-testid="nav-evals" className="hover:underline">
              Evals
            </Link>
          </nav>
        </header>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/jobs" element={<JobsPage />} />
          <Route path="/evals" element={<EvalsPage />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
};
