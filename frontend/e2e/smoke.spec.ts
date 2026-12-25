import { expect, test } from '@playwright/test';

test('auth, PIN lookup, discovery, cart, preview, confirm, track, and logout', async ({ page }) => {
  await page.goto('/');

  // 1. Login via Quick Eval User
  await page.getByRole('button', { name: 'Quick Eval User' }).click();
  await page.getByRole('button', { name: 'Generate Eval Session Token' }).click();
  await expect(page.getByRole('button', { name: 'Discover' })).toBeVisible({ timeout: 15_000 });

  // 2. Open Swiggy-style Location Modal and check multi-locality PIN 500032
  await page.locator('header button[title="Select delivery location or PIN code"]').click();
  await expect(page.getByText('Select Delivery Location')).toBeVisible();
  await page.getByPlaceholder('e.g. 500032, 560001, 508001').fill('500032');
  await page.getByRole('button', { name: 'Check PIN' }).click();
  await expect(page.getByText(/Select Locality \/ Post Office for PIN 500032/i)).toBeVisible();

  // Save full address for 500032
  await page.getByPlaceholder('e.g. Ananya Rao').fill('Ananya Rao');
  await page.getByPlaceholder('10-digit mobile').fill('9876543210');
  await page.getByPlaceholder('Flat 402, B-Block').fill('Flat 402');
  await page.getByPlaceholder('DLF Cyber City Road').fill('DLF Cyber City Road');
  await page.getByRole('button', { name: 'Save & Use Address' }).click();
  await expect(page.getByText('Select Delivery Location')).toBeHidden();

  // 3. Discover restaurants delivering to 500032
  await page.getByRole('button', { name: 'Discover' }).click();
  await expect(page.getByText('Discover Restaurants')).toBeVisible();

  // Check uncovered PIN 508001 shows honest 0-restaurant message
  const pinBox = page.getByPlaceholder('PIN (6 digits)');
  await pinBox.fill('508001');
  await expect(page.getByText(/No restaurants currently deliver to PIN code 508001/i)).toBeVisible({
    timeout: 10_000,
  });

  // Switch back to 500032, open a restaurant menu, add dish, preview & place order
  await pinBox.fill('500032');
  const firstCard = page.locator('main button.group').first();
  await expect(firstCard).toBeVisible({ timeout: 10_000 });
  await firstCard.click();

  const addBtn = page.locator('div.fixed button:has-text("Add"):not([disabled])').first();
  await expect(addBtn).toBeVisible({ timeout: 10_000 });
  await addBtn.click();

  // Close menu modal and proceed to Preview Order
  const closeMenu = page.locator('div.fixed button').first();
  if (await closeMenu.isVisible().catch(() => false)) {
    await closeMenu.click();
  }
  await page.getByRole('button', { name: /Preview Order/i }).first().click();
  await expect(page.getByText('Confirm Your Order')).toBeVisible({ timeout: 10_000 });

  await page.getByRole('button', { name: /Confirm & Place Order/i }).click();
  await expect(page.getByText(/Order ID:/i)).toBeVisible({ timeout: 15_000 });

  // 4. Logout (triggers server-side JWT revocation)
  await page.locator('header button[title="Sign out"]').click();
  await expect(page.getByRole('button', { name: 'Quick Eval User' })).toBeVisible();
});
