import React from 'react';

export const EvalsPage: React.FC = () => {
  return (
    <main className="p-8">
      <h1 data-testid="evals-heading" className="text-3xl font-bold">
        Evaluations
      </h1>
      <p className="mt-2 text-gray-600">
        Evaluation datasets and benchmark results.
      </p>
    </main>
  );
};
