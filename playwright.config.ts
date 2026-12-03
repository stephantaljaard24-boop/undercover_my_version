import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import { AGENT_KEY, AUTH, DANA_SIGNED_IN, JUDGE } from "./e2e/stand-ins";

// The tests run their own backend and dashboard, on their own database and
// ports, so they never touch the data that `npm run dev` uses.
const database = join(tmpdir(), "undercover-e2e.db");

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: "http://localhost:5174" },
  projects: [
    { name: "sign in", testMatch: "sign-in.setup.ts" },
    {
      name: "dashboard",
      dependencies: ["sign in"],
      use: { storageState: DANA_SIGNED_IN },
    },
  ],
  webServer: [
    {
      command: "node e2e/stand-in-agent.ts",
      url: "http://127.0.0.1:8003",
      reuseExistingServer: false,
    },
    {
      command: "node e2e/stand-in-judge.ts",
      url: JUDGE,
      reuseExistingServer: false,
    },
    {
      command: "node e2e/stand-in-auth.ts",
      url: `${AUTH}/auth/v1/.well-known/jwks.json`,
      reuseExistingServer: false,
    },
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: {
        UNDERCOVER_DB: database,
        DATABASE_URL: "",
        UNDERCOVER_AGENT: "http://127.0.0.1:8003",
        UNDERCOVER_API_KEY: AGENT_KEY,
        VITE_SUPABASE_URL: AUTH,
        JUDGE_URL: JUDGE,
        OPENROUTER_API_KEY: "an-e2e-key",
        // A free model in the shell would switch the judge off.
        MODEL_NAME: "",
      },
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: {
        BACKEND_URL: "http://127.0.0.1:8001",
        VITE_SUPABASE_URL: AUTH,
        VITE_SUPABASE_PUBLISHABLE_KEY: "an-e2e-key",
      },
      reuseExistingServer: false,
    },
  ],
});
