# Setup on Debian 12 or 13

## 1. Install Docker

These are the commands from [Docker's guide for Debian](https://docs.docker.com/engine/install/debian/). Skip this step if `docker compose version` already works.

```bash
sudo apt update
sudo apt install ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

To use Docker without `sudo`, run this, then sign out and in again. Members of this group have the same power as root.

```bash
sudo usermod -aG docker $USER
```

## 2. Start SENTINEL CORE

```bash
cd sentinel-core          # the project folder
sh scripts/setup.sh
docker compose up -d --build --wait
```

Open <http://localhost:8080>. On a server without a screen, connect from your own computer with `ssh -L 8080:localhost:8080 user@server` and open the same address.

## 3. Everyday commands

```bash
docker compose ps                 # state of each part
docker compose logs -f api        # messages from the API
docker compose down               # stop, keep the data
docker compose up -d --build      # start again after an update
```

## Back up

A useful backup needs three things together: the database, the evidence vault and `.env`. Stop the API first so that they match.

```bash
docker compose stop api
docker compose exec -T postgres pg_dump -U sentinel sentinel > sentinel.sql
docker run --rm -v sentinel-core-live_app-data:/data:ro -v "$PWD":/backup debian:12 tar czf /backup/evidence-vault.tar.gz -C /data .
docker compose start api
```

Store a copy of `.env` somewhere safe and separate.

## Without Docker

Debian 13 includes Python 3.13. Debian 12 includes Python 3.11, which is too old, so use Docker there. Install Node.js 22 from [nodejs.org](https://nodejs.org/en/download), then:

```bash
sudo apt install python3-venv
sh scripts/start-local.sh
```
