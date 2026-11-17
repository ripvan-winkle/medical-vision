import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

function localAcceptanceCredentials(): Plugin {
  return {
    name: "local-acceptance-credentials",
    apply: "serve",
    configureServer(server) {
      if (
        server.config.server.host !== "127.0.0.1" ||
        server.config.server.port !== 15173
      )
        return;
      server.middlewares.use(
        "/__local_acceptance_credentials",
        async (req, res) => {
          const request = req as unknown as {
            method?: string;
            headers: Record<string, string | string[] | undefined>;
          };
          res.setHeader("Cache-Control", "no-store");
          if (
            request.method !== "GET" ||
            request.headers.host !== "127.0.0.1:15173" ||
            request.headers["sec-fetch-site"] !== "same-origin"
          ) {
            res.statusCode = 404;
            res.end();
            return;
          }
          try {
            const path = resolve(
              server.config.root,
              "../../storage/local/acceptance-review/runtime/accounts.json",
            );
            const accounts = JSON.parse(await readFile(path, "utf8"));
            const user = accounts?.a;
            if (
              user?.username !== "review_a" ||
              typeof user.password !== "string" ||
              !user.password
            )
              throw new Error("Unavailable");
            res.setHeader("Content-Type", "application/json; charset=utf-8");
            res.end(
              JSON.stringify({
                username: user.username,
                password: user.password,
              }),
            );
          } catch {
            res.statusCode = 404;
            res.end();
          }
        },
      );
    },
  };
}

export default defineConfig({
  plugins: [react(), localAcceptanceCredentials()],
  server: {
    host: "127.0.0.1",
    port: 15173,
    strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:18181" } },
  },
});
