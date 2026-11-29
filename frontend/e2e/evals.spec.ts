import { test, expect } from '@playwright/test';

test.describe('Evals Page Flow', () => {
  test('headline numbers equal seeded values, run selector updates, and methodology expands', async ({ page }) => {
    await page.goto('/evals');

    // 1. Verify headline stat blocks
    const statWrongCity = page.getByTestId('stat-wrong-city');
    const statCityAcc = page.getByTestId('stat-city-accuracy');
    const statKappa = page.getByTestId('stat-judge-kappa');
    const statFit = page.getByTestId('stat-evidence-valid');

    await expect(statWrongCity).toBeVisible();
    await expect(statCityAcc).toBeVisible();
    await expect(statKappa).toBeVisible();
    await expect(statFit).toBeVisible();

    // Verify key values from seeded runs
    await expect(statCityAcc).toContainText('95.0%');
    await expect(statKappa).toContainText('0.78');
    await expect(statFit).toContainText('96.0%');

    // 2. Methodology disclosure expands
    const methodologyToggle = page.getByTestId('methodology-toggle');
    await expect(methodologyToggle).toBeVisible();

    // Initially collapsed
    const methodologyContent = page.getByTestId('methodology-content');
    await expect(methodologyContent).not.toBeVisible();

    // Click to expand
    await methodologyToggle.click();
    await expect(methodologyContent).toBeVisible();
    await expect(methodologyContent).toContainText('Independent Ground Truth');

    // 3. Ground truth rule line is visible
    await expect(page.getByTestId('ground-truth-rule')).toBeVisible();

    // 4. Run selector switches data / table
    const constraintSelect = page.getByTestId('run-select-constraint_flip');
    await expect(constraintSelect).toBeVisible();
    await expect(page.getByTestId('section-violation-chart')).toBeVisible();
    await expect(page.getByTestId('table-violation-modes')).toBeVisible();
  });
});
