#!/bin/bash
set -euo pipefail

# Install Docker Engine + Compose v2 plugin on Ubuntu 24.04
apt-get update -y
apt-get install -y ca-certificates curl git
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list

apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
systemctl enable --now docker

# Clone Mini Cloud repository and start the full stack
mkdir -p /opt/mini-cloud
git clone --branch "${repo_branch}" "${repo_url}" /opt/mini-cloud
cd /opt/mini-cloud

cp .env.example .env
sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${jwt_secret_key}|" .env

docker compose up -d --build
