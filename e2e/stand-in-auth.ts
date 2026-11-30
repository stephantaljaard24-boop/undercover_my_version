// Stands in for Supabase Auth in the end-to-end tests. It signs tokens with a key
// of its own, serves the public key, and answers the browser's cross-origin checks.
import { generateKeyPairSync, randomUUID, sign } from "node:crypto";
import { createServer } from "node:http";
import type { IncomingMessage, ServerResponse } from "node:http";
import { text } from "node:stream/consumers";
import { AUTH_PORT, PASSWORD } from "./stand-ins.ts";

const KID = "an-e2e-key";
const LASTS_SECONDS = 3600;
const { publicKey, privateKey } = generateKeyPairSync("ec", {
  namedCurve: "P-256",
});
const keys = {
  keys: [
    {
      ...publicKey.export({ format: "jwk" }),
      kid: KID,
      alg: "ES256",
      use: "sig",
    },
  ],
};

function encoded(part: object): string {
  return Buffer.from(JSON.stringify(part)).toString("base64url");
}

/** A sign-in as Supabase Auth answers one. */
function session(email: string) {
  const expires = Math.floor(Date.now() / 1000) + LASTS_SECONDS;
  const claims = { sub: email, email, aud: "authenticated", exp: expires };
  const unsigned = `${encoded({ alg: "ES256", typ: "JWT", kid: KID })}.${encoded(claims)}`;
  const signature = sign("sha256", Buffer.from(unsigned), {
    key: privateKey,
    dsaEncoding: "ieee-p1363",
  }).toString("base64url");
  return {
    access_token: `${unsigned}.${signature}`,
    token_type: "bearer",
    expires_in: LASTS_SECONDS,
    expires_at: expires,
    refresh_token: randomUUID(),
    user: { id: email, email, aud: "authenticated" },
  };
}

function send(response: ServerResponse, status: number, body?: unknown): void {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(body === undefined ? undefined : JSON.stringify(body));
}

async function signIn(
  request: IncomingMessage,
  response: ServerResponse,
): Promise<void> {
  const sent = JSON.parse(await text(request)) as {
    email?: string;
    password?: string;
  };
  if (sent.email && sent.password === PASSWORD) {
    send(response, 200, session(sent.email));
    return;
  }
  send(response, 400, {
    error_code: "invalid_credentials",
    msg: "Invalid login credentials",
  });
}

createServer((request, response) => {
  response.setHeader("Access-Control-Allow-Origin", "*");
  const url = request.url ?? "";
  if (request.method === "OPTIONS") {
    response.setHeader(
      "Access-Control-Allow-Headers",
      request.headers["access-control-request-headers"] ?? "*",
    );
    response.setHeader("Access-Control-Allow-Methods", "GET, POST");
    send(response, 204);
  } else if (url === "/auth/v1/.well-known/jwks.json") {
    send(response, 200, keys);
  } else if (url.startsWith("/auth/v1/token?grant_type=password")) {
    void signIn(request, response);
  } else if (url.startsWith("/auth/v1/logout")) {
    send(response, 204);
  } else {
    send(response, 404, { msg: "Not found" });
  }
}).listen(AUTH_PORT, "127.0.0.1");
