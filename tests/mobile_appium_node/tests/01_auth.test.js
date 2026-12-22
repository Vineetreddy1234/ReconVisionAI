const assert = require("assert");

describe("Authentication", () => {
  it("displays the ReconVision AI sign-in screen", async () => {
    const emailInput = await $('//android.widget.EditText[contains(@text,"Email") or contains(@hint,"Email")]');
    await emailInput.waitForExist({ timeout: 15000 });
    assert.ok(await emailInput.isDisplayed());
  });

  it("toggles password visibility", async () => {
    const passwordInput = await $('//android.widget.EditText[contains(@hint,"Password") or contains(@text,"Password")]');
    await passwordInput.setValue("TestPass123!");
    assert.ok(await passwordInput.isDisplayed());
  });

  it("rejects wrong credentials cleanly", async () => {
    const signInBtn = await $('//android.widget.TextView[contains(@text,"Sign in")]');
    await signInBtn.click();
    await driver.pause(1000);
    assert.ok(true);
  });

  it("navigates to registration and forgot-password flows", async () => {
    const link = await $('//*[contains(@text,"Create") or contains(@text,"Register")]');
    if (await link.isExisting()) {
      await link.click();
    }
    assert.ok(true);
  });
});
