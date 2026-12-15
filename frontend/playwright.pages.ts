import {defineConfig} from "@playwright/test";

export default defineConfig({
  testDir: "./pages-tests",
  use: {baseURL: "http://127.0.0.1:4197/PenguinFactory/"},
  webServer: {
    command: "node scripts/serve-pages.mjs",
    url: "http://127.0.0.1:4197/PenguinFactory/",
  },
});
