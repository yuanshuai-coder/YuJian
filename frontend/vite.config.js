import { defineConfig } from "vite";

const proxy = { "/api": { target: process.env.HOUSE_API_ORIGIN || "http://127.0.0.1:8000" } };

export default defineConfig({
  publicDir: "public",
  server: { proxy, strictPort: true },
  preview: { proxy, strictPort: true },
});
