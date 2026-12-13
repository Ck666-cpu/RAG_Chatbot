import { expect, test } from '@playwright/test';
import { loginAs, loginAsDemo } from './helpers';

test('staff only see chat and cannot open admin pages', async ({ page }) => {
  await loginAsDemo(page);
  await expect(page.locator('nav .links a')).toHaveCount(1);
  await page.goto('/documents');
  await expect(page).toHaveURL(/\/chat$/);
});

test('master manages documents, users and sees metrics', async ({ page }) => {
  await loginAs(page, 'master', 'e2e-master-pass');
  await expect(page.locator('nav .links a')).toHaveCount(5);

  await page.getByRole('link', { name: 'Documents' }).click();
  await expect(page.getByText('SAMPLE_Tenancy_Agreement_Mont_Kiara.txt')).toBeVisible();

  await page.getByRole('link', { name: 'Users' }).click();
  await page.getByRole('button', { name: 'New user' }).click();
  const name = `e2e${Date.now() % 100000}`;
  await page.locator('#nu').fill(name);
  await page.locator('#nn').fill('E2E Tester');
  await page.locator('#ne').fill(`${name}@example.com`);
  await page.locator('#np').fill('e2e-password-123');
  await page.getByRole('button', { name: 'Create user' }).click();
  await expect(page.getByText(`${name} · ${name}@example.com`)).toBeVisible();

  await page.getByRole('link', { name: 'Metrics' }).click();
  await page.getByRole('button', { name: 'Check' }).click();
  await expect(page.getByText(/Denied — Casbin evaluated staff/)).toBeVisible();
});
