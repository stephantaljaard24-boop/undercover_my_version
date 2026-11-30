// Stands in for the agent's service in the end-to-end tests. It keeps the claims
// the backend told it about and lists them at GET /received, and it keeps what
// each run was started with and lists that at GET /starts.
import { createServer } from "node:http";
import type { ServerResponse } from "node:http";
import { text } from "node:stream/consumers";
import { AGENT_PORT } from "./stand-ins.ts";

const RESUME = /^\/api\/claims\/([^/]+)\/resume$/;
const START = /^\/api\/(dispatches|evaluations)$/;
const received: string[] = [];
const starts: unknown[] = [];

function send(response: ServerResponse, body: unknown): void {
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify(body));
}

createServer((request, response) => {
  const resumed = RESUME.exec(request.url ?? "");
  if (request.method === "POST" && resumed?.[1]) {
    received.push(resumed[1]);
    response.writeHead(202).end();
  } else if (request.method === "POST" && START.test(request.url ?? "")) {
    void text(request).then((body) => {
      starts.push(JSON.parse(body));
      response.writeHead(202).end();
    });
  } else if (request.url === "/received") {
    send(response, received);
  } else if (request.url === "/starts") {
    send(response, starts);
  } else {
    response.writeHead(200).end("ok");
  }
}).listen(AGENT_PORT, "127.0.0.1");
