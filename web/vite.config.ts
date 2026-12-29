import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = "http://127.0.0.1:8000";
const routes = ["login", "documents", "figures", "equipment", "agent", "search", "plate", "overview", "describe-photo", "chat", "health"];

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, proxy: Object.fromEntries(routes.map((r) => [`/${r}`, api])) },
});
