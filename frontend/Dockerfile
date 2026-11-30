# Interface web TraçaBénin : build Vite puis service statique par nginx
FROM node:20-slim AS build
WORKDIR /front
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /front/dist /usr/share/nginx/html
EXPOSE 80
