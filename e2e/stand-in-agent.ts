// Stands in for the agent's service in the end-to-end tests. It keeps the claims
// the backend told it about and lists them at GET /received, and it keeps what
// each run was started with and lists that at GET /starts. For a round of
// improvement it records the start and a handler's decision with the backend, as
// the service does, and the tests play the rest of the round.
import { createServer } from "node:http";
import type { IncomingMessage, ServerResponse } from "node:http";
import { text } from "node:stream/consumers";
import { AGENT_HEADERS, AGENT_PORT, API } from "./stand-ins.ts";

const RESUME = /^\/api\/claims\/([^/]+)\/resume$/;
const START = /^\/api\/(dispatches|evaluations)$/;
const DECIDE = /^\/api\/rounds\/([^/]+)\/proposals\/(\d+)\/(approve|reject)$/;
const received: string[] = [];
const starts: unknown[] = [];

function send(response: ServerResponse, body: unknown, status = 200): void {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(body));
}

/** Record something with the backend, and pass on how it answered. */
async function record(
  response: ServerResponse,
  path: string,
  body: object,
): Promise<void> {
  const answer = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  send(response, await answer.json(), answer.ok ? 202 : answer.status);
}

async function asked(request: IncomingMessage): Promise<object> {
  return JSON.parse((await text(request)) || "{}") as object;
}

async function decide(
  request: IncomingMessage,
  response: ServerResponse,
  [, roundId = "", number = "", verb]: string[],
): Promise<void> {
  const sent = (await asked(request)) as { handler: string; reason?: string };
  const path = `/runs/rounds/${roundId}/proposals/${number}/decision`;
  await record(response, path, {
    approved: verb === "approve",
    handler: sent.handler,
    reason: sent.reason ?? "",
  });
}

createServer((request, response) => {
  const url = request.url ?? "";
  const posted = request.method === "POST";
  const resumed = RESUME.exec(url);
  const decision = DECIDE.exec(url);
  if (posted && resumed?.[1]) {
    received.push(resumed[1]);
    response.writeHead(202).end();
  } else if (posted && START.test(url)) {
    void asked(request).then((body) => {
      starts.push(body);
      response.writeHead(202).end();
    });
  } else if (posted && url === "/api/rounds") {
    void asked(request).then((body) => record(response, "/runs/rounds", body));
  } else if (posted && decision) {
    void decide(request, response, decision);
  } else if (url === "/received") {
    send(response, received);
  } else if (url === "/starts") {
    send(response, starts);
  } else {
    response.writeHead(200).end("ok");
  }
}).listen(AGENT_PORT, "127.0.0.1");
