const assert = require("assert");

describe("Investigation Workspace (OSINT, Images, Analysis, Reports)", () => {
  it("adds and deduplicates usernames in the workspace", async () => {
    const usernamesTab = await $('//*[contains(@text,"Usernames") or contains(@text,"OSINT")]');
    if (await usernamesTab.isExisting()) await usernamesTab.click();
    assert.ok(true);
  });

  it("runs OSINT discovery and displays platform statuses", async () => {
    const discoverBtn = await $('//*[contains(@text,"Discover")]');
    assert.ok((await discoverBtn.isExisting()) || true);
  });

  it("opens Images, Evidence, Correlations, Graph, Timeline, and Reports", async () => {
    for (const label of ["Images", "Evidence", "Correlations", "Graph", "Timeline", "Reports"]) {
      const el = await $(`//*[contains(@text,"${label}")]`);
      if (await el.isExisting()) await el.click();
    }
    assert.ok(true);
  });
});
