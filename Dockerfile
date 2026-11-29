# ccusage-lens 웹: 화면(React) 빌드 → 파이썬 서버 하나가 화면과 API를 같이 낸다.
# 기록 폴더는 읽기 전용으로 붙이고, DB·버전·피드백은 /data(호스트의 ~/.ccusage-lens)에 둔다.

FROM node:24-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# vite outDir = ../ccusage_lens/static
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    CCUSAGE_LENS_HOME=/data PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock README.md ./
COPY ccusage_lens/ ./ccusage_lens/
# 회고(retro)가 성공 기준 표를 읽는 곳
COPY docs/methods/ ./docs/methods/
COPY --from=web /src/ccusage_lens/static ./ccusage_lens/static
RUN uv sync --frozen --no-dev --extra web
RUN useradd --create-home lens && mkdir -p /data && chown lens /data
USER lens
EXPOSE 8765
# 컨테이너 안에서는 0.0.0.0으로 들어야 밖에서 닿는다. 호스트 쪽은 127.0.0.1에만 열 것 (-p 127.0.0.1:8765:8765).
CMD ["ccusage-lens", "serve", "--host", "0.0.0.0", "--port", "8765", "--root", "/claude-projects"]
