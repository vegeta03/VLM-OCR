FROM oven/bun:1 AS builder

WORKDIR /app

COPY package.json bun.lock ./
RUN bun install --frozen-lockfile

COPY index.html tsconfig.json ./
COPY src ./src

ARG PUBLIC_API_BASE=http://localhost:8000
ENV PUBLIC_API_BASE=${PUBLIC_API_BASE}
RUN bun run build

FROM nginx:1.27-alpine AS runtime

COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
