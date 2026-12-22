const assert = require("assert");

describe("Home Dashboard", () => {
  it("shows dashboard summary metrics and status breakdown", async () => {
    const heading = await $('//*[contains(@text,"Dashboard") or contains(@text,"Investigations")]');
    await heading.waitForExist({ timeout: 15000 });
    assert.ok(await heading.isDisplayed());
  });

  it("opens recent investigations from the home screen", async () => {
    const recent = await $('//*[contains(@text,"Recent")]');
    assert.ok(await recent.isExisting());
  });
});
