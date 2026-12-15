import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig(({mode}) => ({
  base: "./",
  build: {
    outDir: mode === "pages" ? "dist-pages" : "dist",
    rolldownOptions: {
      input: {
        factory: resolve(mode === "pages" ? "pages.html" : "index.html"),
        workshop: resolve("workshop/index.html"),
        guidedTour: resolve("guided-tour/index.html"),
      },
    },
  },
}));
