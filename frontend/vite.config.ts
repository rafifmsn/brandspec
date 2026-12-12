import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

export default defineConfig({
  plugins: [tailwindcss(), react()],
  base: "/assets/",
  build: {
    outDir: path.resolve(__dirname, "../src/brandspec/studio/assets"),
    emptyOutDir: true,
    assetsDir: "",
    rollupOptions: {
      output: {
        entryFileNames: "studio.js",
        chunkFileNames: "chunk-[hash].js",
        assetFileNames: (assetInfo) => {
          if (assetInfo.names?.some((n) => n.endsWith(".css"))) {
            return "studio.css";
          }
          return "[name][extname]";
        },
      },
    },
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:4174",
    },
  },
});
