FROM node:24-alpine AS build
WORKDIR /homepage
COPY . .
RUN node build.mjs

FROM nginx:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /homepage/dist /usr/share/nginx/html
EXPOSE 3000
