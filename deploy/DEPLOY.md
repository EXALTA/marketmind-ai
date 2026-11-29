# Putting MarketMind AI online

The app always runs with **mock publishing** (nothing is posted to real social networks) and a team login.
Before going online: set `APP_PASSWORD`, `APP_SECRET`, `APPROVAL_SECRET` and a **new** `OPENROUTER_API_KEY`
in `.env` on the server only. Never commit `.env`.

Server size: Ubuntu 22.04/24.04, 2 vCPU, 4 GB RAM (8 GB if you also run Grafana/Chroma comfortably), 25 GB disk.
Point a domain (e.g. `marketmind.yourdomain.com`) to the server's IP with a DNS A-record.

---------------------------------------------------------------------------------------------------------------
## Option A - Docker (recommended; same as the submission's "one command")
```bash
# 1. install Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
# 2. get the code
git clone https://github.com/EXALTA/marketmind-ai.git && cd marketmind-ai
cp .env.example .env && nano .env            # fill APP_PASSWORD, APP_SECRET, APPROVAL_SECRET, OPENROUTER_API_KEY, GRAFANA_ADMIN_PASSWORD
# 3. put your domains in deploy/Caddyfile and deploy/docker-compose.prod.yml (replace marketmind.example.com)
nano deploy/Caddyfile
# 4. start with HTTPS
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
# 5. open firewall for web only
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
```
Open `https://marketmind.yourdomain.com`. Grafana: `https://grafana.marketmind.yourdomain.com`.
Prometheus and Alertmanager are not exposed to the internet in this setup.
Update later: `git pull && docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build`.

---------------------------------------------------------------------------------------------------------------
## Option B - Directly on the server, without Docker
The app starts the four MCP servers itself as child processes (stdio), so only **one service** is needed.
```bash
sudo apt update && sudo apt install -y python3.11 python3.11-venv nginx certbot python3-certbot-nginx git
sudo useradd --system --create-home marketmind
sudo git clone https://github.com/EXALTA/marketmind-ai.git /opt/marketmind-ai
sudo chown -R marketmind /opt/marketmind-ai && cd /opt/marketmind-ai
sudo -u marketmind python3.11 -m venv .venv
sudo -u marketmind .venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
sudo -u marketmind .venv/bin/pip install -r requirements.txt
sudo -u marketmind cp .env.example .env && sudo -u marketmind nano .env      # fill the secrets; COOKIE_SECURE=1
sudo cp deploy/marketmind.service /etc/systemd/system/ && sudo systemctl enable --now marketmind
sudo cp deploy/nginx-marketmind.conf /etc/nginx/sites-available/marketmind && \
  sudo sed -i 's/marketmind.example.com/marketmind.yourdomain.com/' /etc/nginx/sites-available/marketmind && \
  sudo ln -s /etc/nginx/sites-available/marketmind /etc/nginx/sites-enabled/ && sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d marketmind.yourdomain.com                      # free HTTPS certificate
sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable
```
Logs: `journalctl -u marketmind -f`. Update: `cd /opt/marketmind-ai && sudo -u marketmind git pull && sudo systemctl restart marketmind`.
Monitoring without Docker: install Prometheus and Grafana from their apt repositories and use `monitoring/` configs
(change targets from `app:8000` to `127.0.0.1:8000`), or run only those two with Docker.

Not suitable: shared PHP/cPanel hosting (cannot keep a Python process running or stream replies).

---------------------------------------------------------------------------------------------------------------
## Option C - App platform (Render / Railway) from GitHub
Create a web service from the repo, start command `uvicorn marketmind.x7_app:app --host 0.0.0.0 --port $PORT`,
add the `.env` values as environment variables, and attach a persistent disk mounted at `/app/data_output`
(SQLite files). Grafana/Prometheus need separate services. Free tiers sleep when idle, which breaks streaming
runs in progress - fine for a demo, not for the review.

---------------------------------------------------------------------------------------------------------------
## After deployment - check
- `https://<domain>/health` shows `"auth": true` and `"publish_mode": "mock"`.
- Log in, run the Moseta brief, approve, see it under Published.
- Grafana dashboard "MarketMind AI" shows the run. Send 4 unsafe briefs -> alert banner appears.
- Back up `data_output/` (SQLite: runs, checkpoints, memory, mock portal) regularly.
