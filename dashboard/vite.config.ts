import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // Only `npm run dev:dashboard` reads the .env at the repo's root, for the two
  // VITE_ settings of the sign-in. The tests set their own values.
  envDir: mode === "dotenv" ? ".." : false,
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [{ name: "libraries", test: /node_modules/ }],
        },
      },
    },
  },
  server: {
    proxy: { "/api": process.env.BACKEND_URL ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./test-setup.ts"],
    env: {
      VITE_SUPABASE_URL: "http://auth.test",
      VITE_SUPABASE_PUBLISHABLE_KEY: "a-test-key",
    },
    coverage: {
      include: ["src/**"],
      exclude: ["src/main.tsx"],
      thresholds: { statements: 80 },
    },
  },
}));
