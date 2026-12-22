/**
 * Playwright E2E — Self-service Business Website, Configuration,
 * Manager/Employee Provisioning, Credential Generation, and Web Login.
 */

import { expect, test } from "@playwright/test";

test.describe("Business onboarding & credential generation", () => {
  test("product site -> register business + config -> add dept/manager/employee -> member login", async ({
    page,
  }) => {
    const suffix = Date.now().toString(36);
    const domain = `e2e-${suffix}.example`;
    const adminEmail = `admin@${domain}`;
    const adminPw = "BizPass123!";

    // 1. Product website loads with Sign in & Register business CTAs.
    // The landing page labels the organisation CTA "Business sign up"
    // (footer) / "Book a walkthrough" (header); "Register your business" is
    // the RegisterPage heading, not a link. Match the actual link text.
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: /Beyond Awareness\. Towards Cyber Resilience\./i }),
    ).toBeVisible();
    await page.getByRole("link", { name: /Business sign up/i }).first().click();
    await expect(page).toHaveURL(/\/register\?tab=organisation/);
    await expect(page.getByRole("heading", { name: /Register your business/i })).toBeVisible();

    // 2. Register business with configuration
    await page.getByLabel("Company name").fill(`E2E Business ${suffix}`);
    await page.getByLabel("Admin name").fill("Admin Owner");
    await page.getByLabel("Admin email").fill(adminEmail);
    await page.getByLabel("Admin password").fill(adminPw);
    await page.getByLabel("Starter department").fill("Security Ops");
    await page.getByLabel(/Approved email domains/i).fill(domain);
    await page.getByRole("button", { name: /Register business/i }).click();

    await expect(page.getByRole("status")).toContainText(/Organisation registered/i);
    await page.getByRole("link", { name: /Go to sign in/i }).click();
    await expect(page).toHaveURL(/\/login/);

    // 3. Sign in as the newly registered business admin
    await expect(page.locator("#email")).toBeVisible();
    await page.locator("#email").fill(adminEmail);
    await page.locator("#password").fill(adminPw);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL(/\/admin\/dashboard/);

    // 4. Open People & credentials console, create a second department
    await page.getByRole("link", { name: /People & credentials/i }).first().click();
    await page.waitForURL(/\/admin\/employees/);

    await page.getByRole("button", { name: /Departments/i }).click();
    await page.getByPlaceholder(/Department name/i).fill("Finance");
    await page.getByRole("button", { name: /Create department/i }).click();
    await expect(page.getByText("Finance", { exact: true })).toBeVisible();

    // 5. Invite a manager and generate login credentials
    await page.getByRole("button", { name: /Managers/i }).click();
    await page.getByRole("button", { name: /Add \/ invite manager/i }).click();
    const mgrEmail = `mgr@${domain}`;
    await page.getByPlaceholder("Tariq Mahmood").fill("Tariq Mgr");
    await page.getByPlaceholder("tariq@company.com").fill(mgrEmail);
    await page.getByRole("button", { name: /Create manager/i }).click();

    const credRegion = page.getByRole("region", { name: /Generated credentials/i });
    await expect(credRegion).toBeVisible();
    const mgrPw = (await credRegion.locator("code").first().innerText()).trim();
    expect(mgrPw.length).toBeGreaterThan(8);

    // 6. Add an employee and generate login credentials
    await page.getByRole("button", { name: /Employees/i }).first().click();
    await page.getByRole("button", { name: /Add employee/i }).click();
    const empEmail = `sara@${domain}`;
    await page.getByPlaceholder("Sara Khan").fill("Sara Staff");
    await page.getByPlaceholder("sara@company.com").fill(empEmail);
    await page.getByRole("button", { name: /Create employee/i }).click();

    await expect(credRegion).toBeVisible();
    await expect(credRegion).toContainText(empEmail);
    const empPw = (await credRegion.locator("code").first().innerText()).trim();
    expect(empPw.length).toBeGreaterThan(8);

    // 7. Sign out and sign in as the generated Employee via /login
    await page.getByRole("button", { name: /Sign out/i }).first().click();
    await page.waitForURL(/\/login/);

    await expect(page.locator("#email")).toBeVisible();
    await page.locator("#email").fill(empEmail);
    await page.locator("#password").fill(empPw);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL(/\/my\/dashboard/);
    await expect(page.getByText(/My Cyber Resilience/i)).toBeVisible();

    // First-time employee accepts the privacy/consent modal
    const consentDialog = page.getByRole("dialog", { name: /Before you continue/i });
    if (await consentDialog.isVisible()) {
      await consentDialog.getByRole("checkbox").check();
      await consentDialog.getByRole("button", { name: /Accept and continue/i }).click();
      await expect(consentDialog).not.toBeVisible();
    }

    // 8. Sign out and sign in as the generated Manager via /login
    await page.getByRole("button", { name: /Sign out/i }).first().click();
    await page.waitForURL(/\/login/);

    await expect(page.locator("#email")).toBeVisible();
    await page.locator("#email").fill(mgrEmail);
    await page.locator("#password").fill(mgrPw);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.waitForURL(/\/(department|team)\/dashboard/);
  });
});
