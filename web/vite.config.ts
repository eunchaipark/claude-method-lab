import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 빌드 결과는 파이썬 패키지 안(ccusage_lens/static)으로 낸다: FastAPI가 화면과 API를 같이 내준다(서버 하나).
// npm run dev 때는 /api를 ccusage-lens serve(기본 8765)로 넘긴다.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../ccusage_lens/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});
