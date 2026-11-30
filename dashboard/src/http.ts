import { accessToken } from "./session";

/** Ask the backend, and fail on any answer that is not a success. */
export async function fetchOk(
  path: string,
  init?: RequestInit,
): Promise<Response> {
  const response = await fetch(path, init);
  if (!response.ok) throw new Error(await refusal(path, response));
  return response;
}

/** The backend's own reason for a refusal, or else what failed. */
async function refusal(path: string, response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  return typeof body?.detail === "string"
    ? body.detail
    : `${path} gave ${String(response.status)}`;
}

/** Why something failed, in words. */
export function reasonOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** The headers that say which handler is asking. */
async function asHandler(): Promise<Record<string, string>> {
  const token = await accessToken();
  return token === null ? {} : { Authorization: `Bearer ${token}` };
}

export async function get<T>(path: string): Promise<T> {
  return (await (await fetchOk(path)).json()) as T;
}

/** Read something that is the signed-in handler's own. */
export async function getAsHandler<T>(path: string): Promise<T> {
  const response = await fetchOk(path, { headers: await asHandler() });
  return (await response.json()) as T;
}

/** Do something as the signed-in handler. */
async function send(
  method: "POST" | "PUT",
  path: string,
  body?: object,
): Promise<Response> {
  const headers = await asHandler();
  if (body === undefined) return fetchOk(path, { method, headers });
  return fetchOk(path, {
    method,
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function post(path: string, body?: object): Promise<Response> {
  return send("POST", path, body);
}

export async function put(path: string, body: object): Promise<Response> {
  return send("PUT", path, body);
}
