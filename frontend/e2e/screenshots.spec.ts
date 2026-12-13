import { expect, test } from '@playwright/test';
import { ask, lastAnswer, loginAs, loginAsDemo } from './helpers';

// Regenerates the README screenshots in docs/screenshots (sample documents, scripted answers):
//   npm run build && SCREENSHOTS=1 npx playwright test screenshots --project=desktop
test.skip(!process.env['SCREENSHOTS'], 'set SCREENSHOTS=1 to regenerate the README screenshots');
test.use({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });

const out = (name: string) => `../docs/screenshots/${name}.png`;

test('README screenshots', async ({ page, browser }) => {
  await page.goto('/login');
  await expect(page.getByRole('button', { name: 'Use demo account' })).toBeVisible();
  await page.screenshot({ path: out('login') });

  await loginAsDemo(page);
  await page.getByRole('button', { name: 'What is the notice period for early termination?' }).click();
  const answer = lastAnswer(page);
  await answer.getByRole('button', { name: /Show 1 source/ }).click();
  await expect(page.getByLabel('Suggested follow-up questions').getByRole('button')).toHaveCount(2);
  await answer.getByRole('button', { name: 'Helpful', exact: true }).click();
  await page.waitForTimeout(3800);   // let the toast fade
  await page.screenshot({ path: out('chat') });

  await answer.getByRole('button', { name: 'Open in document' }).click();
  await expect(page.locator('mark')).toBeInViewport();
  await page.screenshot({ path: out('citation') });
  await page.getByRole('button', { name: 'Close' }).click();

  await ask(page, 'Berapa tempoh notis untuk penamatan awal?');
  await expect(lastAnswer(page)).toContainText('Menurut Fasal 7.1');
  await page.waitForTimeout(800);
  await page.screenshot({ path: out('malay') });

  await page.getByRole('button', { name: 'Sign out' }).click();
  await loginAs(page, 'master', 'e2e-master-pass');
  await page.getByRole('link', { name: 'Documents' }).click();
  await expect(page.getByText('SAMPLE_Tenancy_Agreement_Mont_Kiara.txt')).toBeVisible();
  await page.screenshot({ path: out('documents') });
  await page.getByRole('link', { name: 'Metrics' }).click();
  await page.getByRole('button', { name: 'Check' }).click();
  await expect(page.getByText(/Denied — Casbin/)).toBeVisible();
  await page.screenshot({ path: out('metrics'), fullPage: true });

  const phone = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await phone.goto('/login');
  await phone.getByRole('button', { name: 'Use demo account' }).click();
  await ask(phone, 'notice period?');
  await expect(lastAnswer(phone).getByText('Clause 7.1').first()).toBeVisible();
  await phone.waitForTimeout(1500);
  await phone.screenshot({ path: out('mobile') });
});
