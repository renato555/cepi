# Caddy with the built frontend. The Caddyfile is part of the image, so that nothing has to be copied to the server.
FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY app/frontend/package.json app/frontend/package-lock.json ./
RUN npm ci
COPY app/frontend ./
RUN npm run build

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
# For the MCP's pages in AI apps, which need addresses that stay the same.
COPY --from=build /app/node_modules/@fontsource-variable/rethink-sans/files /srv/fonts
