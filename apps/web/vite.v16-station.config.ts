import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 15304,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:18304",
        configure(proxy) {
          proxy.on("proxyReq", (request, incoming) => {
            if (incoming.headers.origin === "http://127.0.0.1:15304")
              request.setHeader("Origin", "http://127.0.0.1:15173");
          });
        },
      },
    },
  },
});
