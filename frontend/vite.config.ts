import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  build: {
    rollupOptions: {
      input: {
        factory: resolve("index.html"),
        workshop: resolve("workshop/index.html"),
        guidedTour: resolve("guided-tour/index.html"),
      },
    },
  },
});
