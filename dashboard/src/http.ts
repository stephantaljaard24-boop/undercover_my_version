/** Ask the backend, and fail on any answer that is not a success. */
export async function fetchOk(
  path: string,
  init?: RequestInit,
): Promise<Response> {
  const response = await fetch(path, init);
  if (!response.ok) throw new Error(await reason(path, response));
  return response;
}

/** The backend's own reason for a refusal, or else what failed. */
async function reason(path: string, response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  return typeof body?.detail === "string"
    ? body.detail
    : `${path} gave ${String(response.status)}`;
}

export async function get<T>(path: string): Promise<T> {
  return (await (await fetchOk(path)).json()) as T;
}

export async function post(path: string, body: object): Promise<Response> {
  return fetchOk(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
