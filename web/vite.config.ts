import { defineConfig } from "vite";

// O build vai direto para dentro do pacote Python, que o FastAPI serve.
// No `npm run dev`, rode o backend com FAKELOC_DEV=1 para aceitar a origem localhost:5173.
export default defineConfig({
  build: { outDir: "../src/fakeloc/static", emptyOutDir: true },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
});
