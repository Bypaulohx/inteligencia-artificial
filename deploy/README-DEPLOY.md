# Pluvia IA — implantacao isolada

Diretorio exclusivo: /opt/pluvia
Container: pluvia-app | Rede: pluvia_net | Porta host: 127.0.0.1:8020 -> 8000
Proxy: bloco "pluvia-ia.duckdns.org" em /etc/caddy/Caddyfile (Caddy systemd).
Domainio publico: https://pluvia-ia.duckdns.org

NENHUM volume e montado: os modelos treinados e metricas sao imutaveis e
pertencem a imagem (publicados no GitHub). Treinamentos NAO rodam no boot.

## Atualizar pelo GitHub
  cd /opt/pluvia/app && git pull origin main
  cd /opt/pluvia && docker compose build && docker compose up -d

## Logs (somente Pluvia)
  docker logs --tail 200 -f pluvia-app
  docker compose -f /opt/pluvia/docker-compose.yml logs --tail 200

## Reiniciar SOMENTE o Pluvia
  docker restart pluvia-app
  # ou: cd /opt/pluvia && docker compose restart

## Nunca fazer
  docker compose down em /opt/acervovivo ou /opt/filazero
  docker system prune / docker volume rm / alterar Caddyfile por substituicao
