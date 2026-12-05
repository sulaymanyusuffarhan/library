import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The browser talks ONLY to relative /api paths; the dev server proxies them to
// the backend inside the sandbox (never expose localhost to the user's browser).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    allowedHosts: [".e2b.app", "localhost"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: { outDir: "dist", sourcemap: false },
});
