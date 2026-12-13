import { expect, test } from '@playwright/test';
import { ask, lastAnswer, loginAsDemo } from './helpers';

test.describe('chat', () => {
  test.beforeEach(async ({ page }) => loginAsDemo(page));

  test('answers with Markdown, sources, feedback and follow-up suggestions', async ({ page }) => {
    await page.getByRole('button', { name: 'What is the notice period for early termination?' }).click();
    const answer = lastAnswer(page);
    await expect(answer.locator('.answer li')).toHaveCount(2);
    await expect(answer.getByText('Clause 7.1').first()).toBeVisible();

    await answer.getByRole('button', { name: /Show 1 source/ }).click();
    await expect(answer.locator('.evidence')).toContainText('Early termination by the Tenant');

    await answer.getByRole('button', { name: 'Helpful', exact: true }).click();
    await expect(answer.getByRole('button', { name: 'Helpful', exact: true })).toHaveClass(/active/);

    const chips = page.getByLabel('Suggested follow-up questions').getByRole('button');
    await expect(chips).toHaveCount(2);
    await chips.first().click();
    await expect(page.locator('.msg.user').last()).toHaveText('How much is the security deposit?');
  });

  test('citation opens the document at the quoted passage', async ({ page }) => {
    await ask(page, 'notice period?');
    const answer = lastAnswer(page);
    await answer.getByRole('button', { name: /Show 1 source/ }).click();
    await answer.getByRole('button', { name: 'Open in document' }).click();

    const viewer = page.getByRole('dialog', { name: /SAMPLE_Tenancy_Agreement_Mont_Kiara/ });
    await expect(viewer.locator('mark')).toContainText('7.1 Early termination by the Tenant');
    await expect(viewer.locator('mark')).toBeInViewport();
    await expect(viewer).toContainText('1. TERM');            // the whole document is shown around it
    await page.getByRole('button', { name: 'Close' }).click();
    await expect(viewer).toBeHidden();
  });

  test('Malay question gets a Malay answer without an English-only grounding score', async ({ page }) => {
    await ask(page, 'Berapa tempoh notis untuk penamatan awal?');
    const answer = lastAnswer(page);
    await expect(answer).toContainText('Menurut Fasal 7.1');
    await expect(answer.getByText(/^Grounding/)).toHaveCount(0);
    await expect(answer.getByText(/^Confidence/)).toBeVisible();
  });

  test('out-of-scope and unanswerable questions are refused with tips', async ({ page }) => {
    await ask(page, 'What is the rent in Penang?');
    await expect(lastAnswer(page)).toContainText('answers questions about Kuala Lumpur only');

    await ask(page, 'Berapa sewa di Penang?');
    await expect(lastAnswer(page)).toContainText('Chatbot ini hanya menjawab soalan tentang Kuala Lumpur');

    await ask(page, 'something unknown');
    await expect(lastAnswer(page)).toContainText(/closest documents found/i);
  });

  test('falls back to a full answer when a proxy blocks streaming', async ({ page }) => {
    await page.route('**/api/crag/query_stream', route => route.fulfill({ status: 502, body: 'Bad gateway' }));
    await ask(page, 'notice period?');
    await expect(lastAnswer(page).getByText('Clause 7.1').first()).toBeVisible();
  });

  test('conversation is kept and can be reopened', async ({ page }) => {
    await ask(page, 'notice period?');
    await expect(lastAnswer(page).getByText('Clause 7.1').first()).toBeVisible();
    await page.reload();
    await page.locator('.sessions .item').first().click();
    await expect(page.locator('.msg')).toHaveCount(2);
  });
});
