#!/usr/bin/env bash
# Primeira instalação na VPS: os passos que precisam de sudo (rodar uma vez só).
#   cd /home/renan/apps/share-finance && sudo bash deploy/install-root.sh
set -euo pipefail
APP=/home/renan/apps/share-finance
DOMAIN=share.adyrenan.online

echo "== serviço systemd"
cp "$APP/deploy/share-finance.service" /etc/systemd/system/share-finance.service
systemctl daemon-reload
systemctl enable --now share-finance

echo "== sudo sem senha para o deploy reiniciar o serviço"
cat > /etc/sudoers.d/share-finance <<'EOF'
renan ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart share-finance, /usr/bin/systemctl status share-finance, /usr/bin/systemctl is-active share-finance
EOF
chmod 440 /etc/sudoers.d/share-finance
visudo -cf /etc/sudoers.d/share-finance

echo "== nginx"
cp "$APP/deploy/nginx-share.adyrenan.online.conf" /etc/nginx/sites-available/$DOMAIN
ln -sf /etc/nginx/sites-available/$DOMAIN /etc/nginx/sites-enabled/$DOMAIN
nginx -t
systemctl reload nginx

echo "== https (certbot)"
certbot --nginx -d $DOMAIN --non-interactive --redirect

echo "== ok"
systemctl is-active share-finance
curl -fsS http://127.0.0.1:8001/api/health && echo
