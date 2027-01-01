import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발할 때는 켜 둔 엔진에 대신 물어본다. 엔진은 자기 주소에서 온 요청만 받는다
const engine = "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: { "/api": { target: engine, changeOrigin: true, ws: true, headers: { origin: engine } } },
  },
});
