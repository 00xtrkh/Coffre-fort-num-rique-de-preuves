FROM node:24-alpine AS build

WORKDIR /app

ARG VITE_DEMO_ENABLED=false
ENV VITE_DEMO_ENABLED=${VITE_DEMO_ENABLED}

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN if [ "$VITE_DEMO_ENABLED" != "true" ]; then rm -rf public/demo; fi && npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
