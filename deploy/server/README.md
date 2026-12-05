# Server setup files

Host-level files for the home server. They are not part of the Docker stack.

Change these before using them on another machine:
- `100.64.53.87` in docker-wait-tailscale.conf (your Tailscale IP)
- `feedforge.tail3369bb.ts.net` and `/home/bigbacts/FeedForge` in renew-feedforge-cert.sh

Install (run from the repo root):

```
sudo install -d /etc/systemd/system/docker.service.d
sudo cp deploy/server/docker-wait-tailscale.conf /etc/systemd/system/docker.service.d/10-wait-tailscale.conf
sudo install -m 750 deploy/server/renew-feedforge-cert.sh /usr/local/bin/renew-feedforge-cert.sh
sudo cp deploy/server/renew-feedforge-cert.service deploy/server/renew-feedforge-cert.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now renew-feedforge-cert.timer
```

What they do:
- docker-wait-tailscale.conf makes Docker start only after the Tailscale address exists, so the web container can bind to it after a reboot.
- The renew script, service and timer refresh the TLS certificate weekly and reload Nginx.