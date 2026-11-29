import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const ROUTES = [
  { name: 'home', path: '/' },
  { name: 'jobs', path: '/jobs' },
  { name: 'evals', path: '/evals' },
  { name: 'chat', path: '/chat' },
  { name: 'index', path: '/index' },
];

test.describe('Accessibility & Axe Audits', () => {
  for (const route of ROUTES) {
    for (const theme of ['light', 'dark'] as const) {
      test(`axe audit zero critical/serious violations on ${route.path} (${theme} mode)`, async ({
        page,
      }) => {
        await page.goto(route.path);

        // Apply theme
        await page.evaluate((th) => {
          if (th === 'dark') {
            document.documentElement.classList.add('dark');
          } else {
            document.documentElement.classList.remove('dark');
          }
        }, theme);

        // Wait for main content to load
        await page.waitForLoadState('networkidle');

        // Full page screenshot artifact
        await page.screenshot({
          path: `playwright-report/screenshots/${route.name}-${theme}.png`,
          fullPage: true,
        });

        // Run axe audit
        const accessibilityScanResults = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .analyze();

        const criticalOrSerious = accessibilityScanResults.violations.filter(
          (v) => v.impact === 'critical' || v.impact === 'serious'
        );

        expect(criticalOrSerious).toEqual([]);
      });
    }
  }

  test('keyboard-only navigation flow on Home page (Tab reaches textareas and Check, Enter submits)', async ({
    page,
  }) => {
    await page.goto('/');

    // Load samples using Tab and Enter
    let focusedTestId = '';
    for (let i = 0; i < 20; i++) {
      await page.keyboard.press('Tab');
      focusedTestId = await page.evaluate(
        () => document.activeElement?.getAttribute('data-testid') || ''
      );
      if (focusedTestId === 'load-sample-posting') {
        await page.keyboard.press('Enter');
        break;
      }
    }
    expect(focusedTestId).toBe('load-sample-posting');

    for (let i = 0; i < 10; i++) {
      await page.keyboard.press('Tab');
      focusedTestId = await page.evaluate(
        () => document.activeElement?.getAttribute('data-testid') || ''
      );
      if (focusedTestId === 'load-sample-resume') {
        await page.keyboard.press('Enter');
        break;
      }
    }
    expect(focusedTestId).toBe('load-sample-resume');

    // Wait for samples to populate inputs and enable check-button
    await expect(page.getByTestId('posting-input')).not.toHaveValue('', { timeout: 5000 });
    await expect(page.getByTestId('resume-input')).not.toHaveValue('', { timeout: 5000 });
    await expect(page.getByTestId('check-button')).toBeEnabled({ timeout: 5000 });

    // Tab to Check button and submit with Enter
    for (let i = 0; i < 20; i++) {
      await page.keyboard.press('Tab');
      focusedTestId = await page.evaluate(
        () => document.activeElement?.getAttribute('data-testid') || ''
      );
      if (focusedTestId === 'check-button') {
        await page.keyboard.press('Enter');
        break;
      }
    }
    expect(focusedTestId).toBe('check-button');

    // Verify result section opens
    await expect(page.getByTestId('result-section')).toBeVisible();
  });
});
