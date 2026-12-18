# The static site, built once and served by nginx. Build from web/.
FROM node:22.24.0-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM nginx:1.30.9-alpine
COPY --from=build /web/out /usr/share/nginx/html
