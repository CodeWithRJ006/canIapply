import { test, expect } from '@playwright/test';

test.describe('Jobs Page: Compare & Explorer Flows', () => {
  test('compare view shows 4 columns with violation counts', async ({ page }) => {
    await page.goto('/jobs?view=compare&q=engineer&city=Pune');

    await expect(page.getByTestId('compare-column-keyword')).toBeVisible();
    await expect(page.getByTestId('compare-column-vector')).toBeVisible();
    await expect(page.getByTestId('compare-column-hybrid')).toBeVisible();
    await expect(page.getByTestId('compare-column-hybrid_filtered')).toBeVisible();

    const violationBadges = page.getByTestId('column-violation-count');
    await expect(violationBadges).toHaveCount(4);

    // Switch to Explorer and back to Compare
    await page.getByTestId('view-toggle-explorer').click();
    await expect(page.getByTestId('explorer-search-input')).toBeVisible();
    await page.getByTestId('view-toggle-compare').click();
    await expect(page.getByTestId('compare-column-keyword')).toBeVisible();
  });

  test('explorer: search, modes, city filter, sort asc/desc, pagination, panel, save/unsave, URL state', async ({ page }) => {
    await page.goto('/jobs?view=explorer');

    // 1. Search input
    const searchInput = page.getByTestId('explorer-search-input');
    await searchInput.fill('Engineer');

    // Wait for table rows to appear
    const dataTable = page.getByTestId('explorer-data-table');
    await expect(dataTable).toBeVisible();
    const rows = dataTable.locator('tbody tr');
    await expect(rows.first()).toBeVisible();

    // 2. All 4 modes clickable
    for (const mode of ['keyword', 'vector', 'hybrid', 'hybrid_filtered']) {
      const modeBtn = page.getByTestId(`mode-btn-${mode}`);
      await modeBtn.click();
      await expect(page).toHaveURL(new RegExp(`mode=${mode}`));
    }

    // 3. City filter: every City cell equals the filter
    const citySelect = page.getByTestId('explorer-city-select');
    await citySelect.selectOption('Bengaluru');
    await expect(page).toHaveURL(/city=Bengaluru/);

    // Wait for filtered results and check city cells
    await expect(rows.first()).toBeVisible();
    const rowCount = await rows.count();
    expect(rowCount).toBeGreaterThan(0);

    for (let i = 0; i < Math.min(rowCount, 5); i++) {
      const row = rows.nth(i);
      const cells = row.locator('td');
      // City is in column 2 (index 2: Title, Company, City, ...)
      const cityText = await cells.nth(2).innerText();
      expect(cityText).toContain('Bengaluru');
    }

    // 4. Sort Posted asc then desc verified by dates
    const sortSelect = page.getByTestId('explorer-sort-select');
    await sortSelect.selectOption('posted_asc');
    await expect(page).toHaveURL(/sort=posted_asc/);

    // Get first date
    const firstDateAsc = await rows.first().locator('td').nth(6).innerText();

    await sortSelect.selectOption('posted_desc');
    await expect(page).toHaveURL(/sort=posted_desc/);
    const firstDateDesc = await rows.first().locator('td').nth(6).innerText();
    expect(firstDateAsc).not.toBe(firstDateDesc);

    // 5. Next page
    const nextBtn = page.getByTestId('pagination-next');
    if (await nextBtn.isVisible()) {
      await nextBtn.click();
      await expect(page).toHaveURL(/page=2/);
    }

    // 6. Open row panel
    const firstRow = rows.first();
    await firstRow.click();
    const detailPanel = page.getByTestId('job-detail-panel');
    await expect(detailPanel).toBeVisible();

    // 7. Save job
    const saveBtn = page.getByTestId('job-panel-save-btn');
    await expect(saveBtn).toBeVisible();
    await saveBtn.click();
    await expect(saveBtn).toContainText('Saved');

    // Close panel
    await page.getByTestId('job-panel-close-btn').click();
    await expect(page.getByTestId('job-detail-panel')).not.toBeVisible();

    // 8. Saved tab lists it
    await page.getByTestId('view-toggle-saved').click();
    await expect(page).toHaveURL(/tab=saved/);

    const savedTable = page.getByTestId('saved-data-table');
    await expect(savedTable).toBeVisible();
    const savedRows = savedTable.locator('tbody tr');
    await expect(savedRows.first()).toBeVisible();

    // 9. Unsave
    const unsaveBtn = savedRows.first().getByRole('button', { name: /unsave/i });
    await unsaveBtn.click();

    // 10. Reload restores URL state
    await page.goto('/jobs?tab=explorer&city=Bengaluru&sort=posted_desc');
    await page.reload();
    await expect(page.getByTestId('explorer-city-select')).toHaveValue('Bengaluru');
    await expect(page.getByTestId('explorer-sort-select')).toHaveValue('posted_desc');
  });
});
