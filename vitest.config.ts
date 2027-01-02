import { defineConfig } from "vitest/config";

import inlineWoff2 from "./scripts/inline-woff2.mjs";

export default defineConfig({
  plugins: [inlineWoff2()],
  test: {
    setupFiles: ["src/test/deckyApi.ts"],
    include: [
      "src/**/*.{test,spec}.?(c|m)[jt]s?(x)",
      "tests/**/*.{test,spec}.?(c|m)[jt]s?(x)",
    ],
    environmentOptions: {
      happyDOM: { settings: { enableIframePageLoading: true } },
    },
  },
});
