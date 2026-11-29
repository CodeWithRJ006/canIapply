import { test, expect } from '@playwright/test';

test.describe('Index Pipeline Page Flow', () => {
  test('seeded runs render with correct totals and table records', async ({ page }) => {
    await page.goto('/index');

    await expect(page.getByTestId('index-page')).toBeVisible();

    // 1. Verify Totals
    const statOpenJobs = page.getByTestId('stat-open-jobs');
    const statWithFacts = page.getByTestId('stat-with-facts');
    const statWithEmbeddings = page.getByTestId('stat-with-embeddings');

    await expect(statOpenJobs).toBeVisible();
    await expect(statWithFacts).toBeVisible();
    await expect(statWithEmbeddings).toBeVisible();

    // Verify open jobs, with facts, with embeddings totals render with positive counts
    await expect(statOpenJobs.locator('.text-2xl')).toHaveText(/[1-9]\d*/);
    await expect(statWithFacts.locator('.text-2xl')).toHaveText(/[1-9]\d*/);
    await expect(statWithEmbeddings.locator('.text-2xl')).toHaveText(/[1-9]\d*/);

    // 2. Ingest runs table
    const table = page.getByTestId('ingest-runs-table');
    await expect(table).toBeVisible();

    const rows = table.locator('tbody tr');
    await expect(rows.first()).toBeVisible();
    const count = await rows.count();
    expect(count).toBeGreaterThan(0);
  });
});
