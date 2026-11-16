import { createHash } from "node:crypto";
import { appendFileSync, existsSync, readFileSync, unlinkSync } from "node:fs";
import { createServer, request } from "node:http";
import path from "node:path";

const [work, dist] = process.argv.slice(2);
const host = "vision-v081-e-supp.localhost:15180";
const origin = "http://" + host;
const media = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript",
  ".css": "text/css",
  ".png": "image/png",
};
const digest = (key) => createHash("sha256").update(key).digest("hex");
const trace = (event) =>
  appendFileSync(
    path.join(work, "operations.jsonl"),
    JSON.stringify(event) + "\n",
  );
const operationKey = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;

createServer((req, res) => {
  if (req.headers.host !== host) return res.writeHead(421).end();
  const pathname = new URL(req.url, origin).pathname;
  if (!pathname.startsWith("/api/")) {
    const file = path.resolve(dist, "." + pathname);
    if (file !== dist && !file.startsWith(dist + path.sep))
      return res.writeHead(404).end();
    const entry = path.extname(pathname) ? file : path.join(dist, "index.html");
    try {
      const contents = readFileSync(entry);
      return res
        .writeHead(200, {
          "Cache-Control": "no-store",
          "Content-Type":
            media[path.extname(entry)] || "application/octet-stream",
        })
        .end(contents);
    } catch {
      return res.writeHead(404).end();
    }
  }
  if (req.headers.origin && req.headers.origin !== origin)
    return res.writeHead(403).end();
  const headers = { ...req.headers };
  if (headers.origin === origin) headers.origin = "http://127.0.0.1:15173";
  const draftWrite = req.method === "PUT" && pathname.endsWith("/draft");
  const revisionWrite =
    req.method === "POST" && pathname.endsWith("/revisions");
  const target = draftWrite ? "draft" : revisionWrite ? "revision" : null;
  const key = req.headers["idempotency-key"];
  const flag = target && path.join(work, "fail-" + target);
  const recovery =
    req.method === "GET" &&
    pathname.match(/\/(draft|revision)-operations\/([a-f0-9-]+)$/i);
  const upstream = request(
    {
      hostname: "127.0.0.1",
      port: 18280,
      path: req.url,
      method: req.method,
      headers,
    },
    (reply) => {
      if (
        flag &&
        typeof key === "string" &&
        operationKey.test(key) &&
        existsSync(flag) &&
        reply.statusCode < 300
      ) {
        unlinkSync(flag);
        reply.on("end", () => {
          trace({
            operation: target,
            event: "response_replaced_after_commit",
            keySha256: digest(key),
            upstream: reply.statusCode,
            client: 503,
          });
          res
            .writeHead(503, { "Content-Type": "application/json" })
            .end('{"detail":"isolated receipt response replaced"}');
        });
        reply.resume();
        return;
      }
      if (recovery && operationKey.test(recovery[2])) {
        trace({
          operation: recovery[1],
          event: "lookup",
          keySha256: digest(recovery[2]),
          upstream: reply.statusCode,
          client: reply.statusCode,
        });
      }
      res.writeHead(reply.statusCode, reply.headers);
      reply.pipe(res);
    },
  );
  upstream.on("error", () => {
    if (!res.headersSent) res.writeHead(502);
    res.end();
  });
  req.pipe(upstream);
}).listen(15180, "127.0.0.1");
