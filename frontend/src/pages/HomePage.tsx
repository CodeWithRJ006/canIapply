import React from 'react';

export const HomePage: React.FC = () => {
  return (
    <main className="p-8">
      <h1 data-testid="home-heading" className="text-3xl font-bold">
        CanIApply
      </h1>
      <p className="mt-2 text-gray-600">
        Verify job requirements against your resume with evidence-backed quotes.
      </p>
    </main>
  );
};
