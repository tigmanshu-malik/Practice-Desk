import { expect, test } from '@playwright/test';
import path from 'node:path';

const fixtures = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../../fixtures/UBI_SDE_Dense_Demo_Fixtures');
const shots = process.env.E2E_SCREENSHOTS;

test('register, create firm and client, upload, inspect and ask with citations', async ({ page }) => {
  const email = `e2e-${Date.now()}@example.test`;
  await page.goto('/app/');
  await page.getByRole('button', { name: 'Create account' }).first().click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('short');
  await page.locator('button.primary', { hasText: 'Create account' }).click();
  await expect(page.getByRole('alert')).toContainText('at least 12');
  await page.getByLabel('Password').fill('e2e-password-123456');
  await page.locator('button.primary', { hasText: 'Create account' }).click();

  await page.getByPlaceholder('Firm name').fill('E2E Practice');
  await page.getByRole('button', { name: 'Create firm' }).click();
  await expect(page.getByText('Your role: owner')).toBeVisible();
  await page.getByPlaceholder('New client name').fill('Juniper Transit');
  await page.getByRole('button', { name: 'Add client workspace' }).click();
  if (shots) await page.screenshot({ path: `${shots}/01-firm-dashboard.png` });
  await page.getByRole('button', { name: 'Open' }).first().click();

  await page.getByLabel('Upload documents').setInputFiles([
    path.join(fixtures, '01_Juniper_Transit/01_steel_tax_invoice.pdf'),
    path.join(fixtures, '01_Juniper_Transit/03_safety_footwear_invoice.pdf'),
    path.join(fixtures, '04_OCR_And_Recovery/timber_invoice_handwritten_rotated.jpg'),
  ]);
  await expect(page.getByText('3 file(s) accepted')).toBeVisible();
  await expect(page.locator('.status.ready')).toHaveCount(3, { timeout: 150_000 });
  if (shots) await page.screenshot({ path: `${shots}/02-workspace-documents.png` });

  await page.getByRole('row', { name: /01_steel_tax_invoice/ }).getByRole('button', { name: 'Inspect' }).click();
  await page.getByRole('button', { name: 'Fields' }).click();
  await expect(page.getByText('vendor name')).toBeVisible();
  if (shots) await page.screenshot({ path: `${shots}/03-inspector-fields.png` });
  await page.getByRole('button', { name: 'Close' }).click();

  await page.getByRole('button', { name: 'Ask the documents' }).click();
  await page.getByLabel('Question').fill('What is the grand total of the steel tax invoice?');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.locator('.answer').last()).toBeVisible({ timeout: 90_000 });
  const firstSource = page.locator('.cite, .source').first();
  await firstSource.click();
  await expect(page.getByLabel('Document inspector').locator('img')).toBeVisible();
  if (shots) await page.screenshot({ path: `${shots}/04-assistant-citation.png` });

  await page.getByLabel('Question').fill('zzzz completely unrelated qwerty');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.locator('.answer').last()).toContainText(/Not found|No verifiable/);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('button', { name: 'Sign in' }).first()).toBeVisible();
});
