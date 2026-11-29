/* eslint-disable react-refresh/only-export-components */
import React, { createContext, useContext, useState, useCallback } from 'react';
import { fetchSamples } from '../api/client';

interface ResumeContextType {
  resumeText: string;
  setResumeText: (text: string) => void;
  postingText: string;
  setPostingText: (text: string) => void;
  loadSampleResume: () => Promise<void>;
  isResumeLoading: boolean;
}

const ResumeContext = createContext<ResumeContextType | undefined>(undefined);

export const ResumeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [resumeText, setResumeText] = useState<string>('');
  const [postingText, setPostingText] = useState<string>('');
  const [isResumeLoading, setIsResumeLoading] = useState<boolean>(false);

  const loadSampleResume = useCallback(async () => {
    setIsResumeLoading(true);
    try {
      const samples = await fetchSamples();
      const sample = samples.resume || samples.sample_resume || '';
      setResumeText(sample);
    } catch {
      // In-memory fallback if /api/samples fails
    } finally {
      setIsResumeLoading(false);
    }
  }, []);

  return (
    <ResumeContext.Provider
      value={{
        resumeText,
        setResumeText,
        postingText,
        setPostingText,
        loadSampleResume,
        isResumeLoading,
      }}
    >
      {children}
    </ResumeContext.Provider>
  );
};

export function useResume(): ResumeContextType {
  const context = useContext(ResumeContext);
  const [localResume, setLocalResume] = useState<string>('');
  const [localPosting, setLocalPosting] = useState<string>('');
  const [localLoading, setLocalLoading] = useState<boolean>(false);

  const localLoadSample = useCallback(async () => {
    setLocalLoading(true);
    try {
      const samples = await fetchSamples();
      setLocalResume(samples.resume || samples.sample_resume || '');
    } finally {
      setLocalLoading(false);
    }
  }, []);

  if (context) {
    return context;
  }

  return {
    resumeText: localResume,
    setResumeText: setLocalResume,
    postingText: localPosting,
    setPostingText: setLocalPosting,
    loadSampleResume: localLoadSample,
    isResumeLoading: localLoading,
  };
}
