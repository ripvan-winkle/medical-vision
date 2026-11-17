import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Isolated local review only; the normal Vite entry uses vite.config.ts.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1", port: 15194, strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:18194", configure(proxy) {
      proxy.on("proxyReq", (outgoing, incoming) => {
        const request = incoming as unknown as { headers: Record<string, string | undefined> };
        const target = outgoing as unknown as { setHeader: (key: string, value: string) => void };
        if (request.headers.origin === "http://127.0.0.1:15194") target.setHeader("Origin", "http://127.0.0.1:15173");
      });
    } } },
  },
});
