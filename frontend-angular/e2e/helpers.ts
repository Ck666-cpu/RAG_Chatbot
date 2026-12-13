import { Page, expect } from '@playwright/test';

export async function loginAsDemo(page: Page) {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Use demo account' }).click();
  await expect(page).toHaveURL(/\/chat$/);
}

export async function loginAs(page: Page, username: string, password: string) {
  await page.goto('/login');
  await page.locator('#u').fill(username);
  await page.locator('#p').fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/chat$/);
}

export async function ask(page: Page, question: string) {
  await page.getByLabel('Your question').fill(question);
  await page.keyboard.press('Enter');
}

export const lastAnswer = (page: Page) => page.locator('.msg.bot').last();
