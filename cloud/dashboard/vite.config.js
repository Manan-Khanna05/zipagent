import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// The dashboard is a pure SPA; in dev it proxies the backend API so the browser
// can call /v1/* without CORS. Point VITE_API_PROXY at your running backend.
var apiTarget = process.env.VITE_API_PROXY || "http://localhost:8000";
export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        proxy: {
            "/v1": { target: apiTarget, changeOrigin: true },
        },
    },
});
