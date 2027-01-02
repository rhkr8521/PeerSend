#!/bin/sh
# nginx 이미지가 시작할 때 부른다. 확인하는 프로그램이 멈추면 다시 켠다
(while :; do su -s /bin/sh nginx -c "exec node /status/check.mjs"; sleep 10; done) &
