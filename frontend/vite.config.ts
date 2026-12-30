import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwind from "@tailwindcss/vite";
const revision = process.env.REVISION ?? "";
export default defineConfig({
  define: {
    "import.meta.env.READER_REVISION": JSON.stringify(
      /^[a-f0-9]{40}$/i.test(revision) ? revision.slice(0, 7) : "",
    ),
  },
  plugins: [vue(), tailwind()],
  server: {
    host: "127.0.0.1",
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8080" },
  },
});
