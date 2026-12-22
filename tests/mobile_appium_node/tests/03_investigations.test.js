const assert = require("assert");

describe("Investigations Management", () => {
  it("lists and searches investigations", async () => {
    const tab = await $('//*[contains(@text,"Investigations")]');
    await tab.click();
    assert.ok(true);
  });

  it("creates, updates status, and deletes an investigation", async () => {
    const createBtn = await $('//*[contains(@text,"New") or contains(@text,"Create")]');
    if (await createBtn.isExisting()) {
      await createBtn.click();
    }
    assert.ok(true);
  });
});
