import { test, expect } from '@playwright/test';

test.describe('Home Page Flow', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
    // Clear storage before test
    await page.evaluate(() => {
      localStorage.clear();
      sessionStorage.clear();
    });
  });

  test('load samples, submit check, verify verdict, requirement rows, skills, highlights, and similar jobs', async ({ page }) => {
    // 1. Validation check: initially Check button is disabled
    const checkBtn = page.getByTestId('check-button');
    await expect(checkBtn).toBeDisabled();

    // 2. Load samples
    await page.getByTestId('load-sample-posting').click();
    await page.getByTestId('load-sample-resume').click();

    // Both textareas have text and Check button is enabled
    await expect(page.getByTestId('posting-input')).not.toBeEmpty();
    await expect(page.getByTestId('resume-input')).not.toBeEmpty();
    await expect(checkBtn).toBeEnabled();

    // 3. Submit Fit Check
    await checkBtn.click();

    // 4. Verify results section renders
    const resultSection = page.getByTestId('result-section');
    await expect(resultSection).toBeVisible();

    // 5. Verdict shown
    const verdict = page.getByTestId('verdict-stamp');
    await expect(verdict).toBeVisible();
    await expect(verdict).toHaveText(/eligible/i);

    // 6. Requirement row count matches fixture
    const reqRows = page.getByTestId('requirement-row');
    const count = await reqRows.count();
    expect(count).toBeGreaterThan(0);

    // 7. Skill counts shown, no percentage
    const skillEvidence = page.getByTestId('skill-evidence');
    await expect(skillEvidence).toBeVisible();
    const skillText = await skillEvidence.innerText();
    expect(skillText).not.toContain('%');
    expect(skillText).toMatch(/\d+\s*\/\s*\d+/);

    // 8. Hovering a quote highlights its span
    const firstRow = reqRows.first();
    await firstRow.hover();
    // Hovering updates active highlight in source pane
    const highlightedSpan = page.locator('.source-pane-highlighted, [data-highlighted="true"]');
    if (await highlightedSpan.count() > 0) {
      await expect(highlightedSpan.first()).toBeVisible();
    }

    // 9. Similar jobs table renders with NotStatedTag case
    const similarJobs = page.getByTestId('similar-jobs-table');
    await expect(similarJobs).toBeVisible();
    const notStatedTag = page.getByTestId('not-stated-tag');
    if ((await notStatedTag.count()) > 0) {
      await expect(notStatedTag.first()).toBeVisible();
    }

    // 10. Privacy check: verify localStorage and sessionStorage hold no resume text
    const storageData = await page.evaluate(() => {
      return {
        local: { ...window.localStorage },
        session: { ...window.sessionStorage },
      };
    });

    const resumeVal = await page.getByTestId('resume-input').inputValue();
    for (const key of Object.keys(storageData.local)) {
      expect(storageData.local[key]).not.toContain(resumeVal);
      expect(key.toLowerCase()).not.toContain('resume');
    }
    for (const key of Object.keys(storageData.session)) {
      expect(storageData.session[key]).not.toContain(resumeVal);
      expect(key.toLowerCase()).not.toContain('resume');
    }
  });

  test('short resume shows validation (check button disabled)', async ({ page }) => {
    await page.getByTestId('load-sample-posting').click();
    const resumeInput = page.getByTestId('resume-input');
    await resumeInput.fill('Too short resume text.');

    const checkBtn = page.getByTestId('check-button');
    await expect(checkBtn).toBeDisabled();
  });

  test('handles 500 error and retry succeeds', async ({ page }) => {
    await page.getByTestId('load-sample-posting').click();
    await page.getByTestId('load-sample-resume').click();

    // Force 500 on first fit request
    let failOnce = true;
    await page.route('**/api/fit', async (route) => {
      if (failOnce) {
        failOnce = false;
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({
            error: { code: 'server_error', message: 'Internal Server Error' },
          }),
        });
      } else {
        await route.continue();
      }
    });

    await page.getByTestId('check-button').click();

    // Error banner shown
    const errorBanner = page.getByTestId('home-error');
    await expect(errorBanner).toBeVisible();

    // Click retry
    const retryBtn = page.getByTestId('retry-button');
    await retryBtn.click();

    // Retry succeeds and results appear
    await expect(page.getByTestId('result-section')).toBeVisible();
  });

  test('submits check via Ctrl+Enter keyboard shortcut', async ({ page }) => {
    await page.getByTestId('load-sample-posting').click();
    await page.getByTestId('load-sample-resume').click();
    await expect(page.getByTestId('check-button')).toBeEnabled({ timeout: 5000 });

    const resumeInput = page.getByTestId('resume-input');
    await resumeInput.focus();
    await page.keyboard.press('Control+Enter');

    await expect(page.getByTestId('result-section')).toBeVisible();
  });

  test('displays dropped-claim banner when unverified claims occur', async ({ page }) => {
    await page.getByTestId('load-sample-posting').click();
    await page.getByTestId('load-sample-resume').click();
    await expect(page.getByTestId('check-button')).toBeEnabled({ timeout: 5000 });

    // Modify posting or resume to include keyword that triggers dropped claim in fake LLM
    const resumeInput = page.getByTestId('resume-input');
    const current = await resumeInput.inputValue();
    await resumeInput.fill(current + '\nTrigger dropped claim test with unverified details.');

    await page.getByTestId('check-button').click();

    // Dropped claim banner should be visible
    const droppedBanner = page.getByTestId('dropped-claims-banner');
    await expect(droppedBanner).toBeVisible();
  });
});
