import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const cibleApi = process.env.VITE_API_PROXY || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/auth": { target: cibleApi, changeOrigin: true },
      "/agents": { target: cibleApi, changeOrigin: true },
      "/health": { target: cibleApi, changeOrigin: true },
      "/audit": { target: cibleApi, changeOrigin: true },
      "/preuves": { target: cibleApi, changeOrigin: true },
      "/operations-preuves": { target: cibleApi, changeOrigin: true },
    },
  },
});
