#!/bin/sh
set -e
tailscale cert --cert-file /etc/ssl/tailscale/feedforge.crt --key-file /etc/ssl/tailscale/feedforge.key feedforge.tail3369bb.ts.net
docker compose -f /home/bigbacts/FeedForge/docker-compose.yml exec -T web nginx -s reload