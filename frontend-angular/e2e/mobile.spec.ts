import { expect, test } from '@playwright/test';
import { ask, lastAnswer, loginAsDemo } from './helpers';

test('chat works on a phone without horizontal scrolling', async ({ page }) => {
  await loginAsDemo(page);
  await ask(page, 'notice period?');
  await expect(lastAnswer(page).getByText('Clause 7.1').first()).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
});
