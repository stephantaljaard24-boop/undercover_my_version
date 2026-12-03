// Where the end-to-end tests' stand-ins listen, and what signs a handler in.
export const AGENT_PORT = 8003;
/** The tests' own backend. */
export const API = "http://127.0.0.1:8001/api";
export const AUTH_PORT = 8004;
export const JUDGE_PORT = 8006;
export const AUTH = `http://127.0.0.1:${String(AUTH_PORT)}`;
export const JUDGE = `http://127.0.0.1:${String(JUDGE_PORT)}`;
export const PASSWORD = "an-e2e-password";
/** The browser's saved sign-in as Dana Whitfield, which the specs start with. */
export const DANA_SIGNED_IN = "e2e/.auth/dana.json";
/** What the agent's service and the tests that play it send the backend. */
export const AGENT_KEY = "an-e2e-key-of-at-least-thirty-two-characters";
export const AGENT_HEADERS = { "X-API-Key": AGENT_KEY };
