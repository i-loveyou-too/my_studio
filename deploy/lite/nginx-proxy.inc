# /etc/nginx/nyang-studio-proxy.inc
proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header Connection "";
# proxy_read_timeout은 위치마다 따로 (기본 60s, 스트림 1h)
