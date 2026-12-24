# syntax=docker/dockerfile:1

# ---- Dependencies: exact versions from the lockfile ----
FROM node:24-slim AS deps
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---- Build: standalone output (server.js plus only the traced node_modules) ----
FROM node:24-slim AS builder
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXT_OUTPUT=standalone
# The /api/* rewrite target is read from next.config.ts at build time, so it is a build argument.
ARG API_ORIGIN=http://app:8000
ENV API_ORIGIN=${API_ORIGIN}
COPY --from=deps /web/node_modules ./node_modules
COPY . .
RUN npm run build

# ---- Runtime: no npm, no sources, non-root ----
FROM node:24-slim AS runtime
WORKDIR /web
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=builder --chown=node:node /web/.next/standalone ./
COPY --from=builder --chown=node:node /web/.next/static ./.next/static
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/login').then(r => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
CMD ["node", "server.js"]
