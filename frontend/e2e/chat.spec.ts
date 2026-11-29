import { test, expect } from '@playwright/test';

test.describe('Chat Page Flow', () => {
  test('send message, inspect steps rail, open cited job panel, add preference chip, reload keeps it, and remove chip', async ({ page }) => {
    await page.goto('/chat');

    // 1. Initial page state
    await expect(page.getByTestId('chat-page')).toBeVisible();

    // 2. Load sample resume if missing
    const loadResumeBtn = page.getByTestId('load-sample-resume-btn');
    if (await loadResumeBtn.isVisible()) {
      await loadResumeBtn.click();
      await expect(page.getByTestId('resume-loaded-banner')).toBeVisible();
    }

    // 3. Send scripted message: "Find backend roles in Bengaluru"
    const chatInput = page.getByTestId('chat-input');
    await chatInput.fill('Find backend roles in Bengaluru');
    await page.getByTestId('chat-send-btn').click();

    // 4. Verify assistant reply appears
    const assistantMsg = page.getByTestId('chat-message-assistant');
    await expect(assistantMsg.first()).toBeVisible();

    // 5. Steps rail shows search_jobs
    const stepsList = page.getByTestId('agent-steps-list');
    await expect(stepsList).toBeVisible();
    await expect(stepsList).toContainText('search_jobs');

    // 6. Cited job link opens panel
    const citedLinks = page.getByTestId('cited-job-link');
    if (await citedLinks.count() > 0) {
      await citedLinks.first().click();
      await expect(page.getByTestId('chat-job-detail-panel')).toBeVisible();
      // Close panel
      await page.keyboard.press('Escape');
    }

    // 7. Send "only Bengaluru" to add a preference chip
    await chatInput.fill('only Bengaluru');
    await page.keyboard.press('Enter');

    // Wait for response and city preference chip
    const cityChip = page.getByTestId('preference-chip-city');
    await expect(cityChip).toBeVisible();
    await expect(cityChip).toContainText('Bengaluru');

    // 8. Reload keeps preference chip (stored in server session)
    await page.reload();
    await expect(page.getByTestId('preference-chip-city')).toBeVisible();

    // 9. Remove chip
    const removeCityBtn = page.getByTestId('remove-preference-city');
    await removeCityBtn.click();
    await expect(page.getByTestId('preference-chip-city')).not.toBeVisible();
  });
});
