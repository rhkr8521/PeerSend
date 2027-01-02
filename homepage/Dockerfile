FROM node:24-alpine AS build
WORKDIR /homepage
COPY . .
RUN node build.mjs

FROM nginx:stable-alpine
RUN apk add --no-cache nodejs && install -d -o nginx -g nginx /data
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY status/check.mjs /status/check.mjs
COPY status/start.sh /docker-entrypoint.d/50-status.sh
COPY --from=build /homepage/dist /usr/share/nginx/html
# 공개 터널의 상태 기록. 볼륨을 붙이지 않으면 컨테이너와 함께 사라진다
VOLUME /data
EXPOSE 3000
