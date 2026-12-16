# Deployment

## Docker

Docker is not installed on the current workstation, so Docker builds could not be executed here.

```powershell
docker compose build
docker compose up -d
docker compose logs -f
docker compose down
```

Stopping with `docker compose down` preserves the named `carbontrace-mongodb` volume.

Set `SECRET_KEY` to a random value of at least 32 characters and set `CORS_ORIGINS` before production startup. MongoDB is internal to Compose and not published to the host.
