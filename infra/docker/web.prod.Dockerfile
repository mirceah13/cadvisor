# ============================================================
# Web Frontend — Production Dockerfile (multi-stage)
# Stage 1: build Next.js static assets
# Stage 2: minimal runtime image
# NEXT_PUBLIC_* vars must be passed as build-args (baked at build time)
# ============================================================
FROM node:20-alpine AS builder

WORKDIR /app

# Build args — Vercel/Railway inject these at image-build time
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_APP_NAME=CADVisor
ARG NEXT_PUBLIC_APP_URL
ARG NEXT_PUBLIC_MAX_FILE_SIZE_MB=500

ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_APP_NAME=$NEXT_PUBLIC_APP_NAME
ENV NEXT_PUBLIC_APP_URL=$NEXT_PUBLIC_APP_URL
ENV NEXT_PUBLIC_MAX_FILE_SIZE_MB=$NEXT_PUBLIC_MAX_FILE_SIZE_MB
ENV NEXT_TELEMETRY_DISABLED=1

# The build needs the dev dependencies (TypeScript, Tailwind); the runtime
# stage below takes only Next's standalone output, so none of them ship.
COPY apps/web/package*.json ./
RUN npm ci

COPY apps/web/ .
# The app has no public/ folder today; the runtime stage copies one either way
RUN mkdir -p public && NODE_ENV=production npm run build

# ---- Runtime stage ----
FROM node:20-alpine AS runner

WORKDIR /app
ENV NODE_ENV=production

# Listen on every interface inside the container, not just localhost
ENV HOSTNAME=0.0.0.0
ENV PORT=3000
ENV NEXT_TELEMETRY_DISABLED=1

# Only the built output and its runtime dependencies, owned by an unprivileged user
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
COPY --from=builder --chown=node:node /app/public ./public

USER node
EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD wget -qO /dev/null "http://127.0.0.1:${PORT}/" || exit 1

# Next.js standalone server; a host that sets $PORT overrides the default
CMD ["node", "server.js"]
