describe("ReconVision AI mobile", () => {
  it("loads app configuration", () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const appJson = require("../app.json");
    expect(appJson.expo.name).toBeTruthy();
  });
});
