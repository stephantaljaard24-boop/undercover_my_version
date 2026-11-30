// Stands in for OpenRouter's Decisions endpoint in the end-to-end tests, so none
// asks Jev. Every explanation gets a B, on the same grounds and not the same
// section.
import { createServer } from "node:http";
import { JUDGE_PORT } from "./stand-ins.ts";

const reply = JSON.stringify({
  answers: {
    grade: {
      type: "score",
      score: 2,
      probabilities: { "0": 0, "1": 0.1, "2": 0.8, "3": 0.1 },
    },
    same_grounds: { type: "noul", noul: 0.9 },
    same_section: { type: "noul", noul: 0.2 },
  },
  model: "typesafe/jev-1.13",
  usage: { input_tokens: 400, output_tokens: 10, cost: 0.00002 },
});

createServer((request, response) => {
  const asked =
    request.method === "POST" && request.url === "/api/alpha/decisions";
  request.resume();
  request.on("end", () => {
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(asked ? reply : "{}");
  });
}).listen(JUDGE_PORT, "127.0.0.1");
