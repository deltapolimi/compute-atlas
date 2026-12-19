# Deployment

Proposal: one small Linux VM (2 vCPU, 4 GB RAM is plenty) running the same Docker Compose
setup as local development, behind Caddy for HTTPS. The Next.js frontend can be hosted
separately (for example on Vercel's free tier) and calls the API with `CA_FRONTEND_TOKEN`.

## Steps

1. Install Docker on the VM and point a DNS record (for example `api.example.org`) at it.
2. Clone the repository and create `.env` from `.env.example` with a strong
   `POSTGRES_PASSWORD` and `CA_FRONTEND_TOKEN`.
3. Set `CA_DOMAIN` in `.env` and start everything with the production override:

   ```sh
   docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
   ```

Caddy obtains and renews the TLS certificate automatically. Only ports 80 and 443 are exposed.

## Images

On every push to `main`, CI publishes `ghcr.io/deltapolimi/compute-atlas:latest` and a tag
per commit. The VM can pull that image instead of building.

## Backups

```sh
docker compose exec db pg_dump -U atlas atlas | gzip > backup-$(date +%F).sql.gz
```

The data can always be rebuilt by running the ETL, but backups keep the raw record history.
