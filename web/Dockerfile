FROM node:20-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

ARG VITE_ALLOW_DEV_AUTH=false
ARG VITE_API_ORIGIN=
ARG VITE_SUPABASE_URL=
ARG VITE_SUPABASE_ANON_KEY=
ARG VITE_FIREBASE_API_KEY=

ENV VITE_ALLOW_DEV_AUTH=${VITE_ALLOW_DEV_AUTH} \
    VITE_API_ORIGIN=${VITE_API_ORIGIN} \
    VITE_SUPABASE_URL=${VITE_SUPABASE_URL} \
    VITE_SUPABASE_ANON_KEY=${VITE_SUPABASE_ANON_KEY} \
    VITE_FIREBASE_API_KEY=${VITE_FIREBASE_API_KEY}

COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS runtime

RUN rm -f /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
