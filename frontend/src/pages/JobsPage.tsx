import React from 'react';

export const JobsPage: React.FC = () => {
  return (
    <main className="p-8">
      <h1 data-testid="jobs-heading" className="text-3xl font-bold">
        Jobs
      </h1>
      <p className="mt-2 text-gray-600">
        Open jobs you can apply to from a live index of public postings.
      </p>
    </main>
  );
};
