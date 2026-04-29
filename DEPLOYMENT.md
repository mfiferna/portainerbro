# Deployment Guide for PortainerBro with Traefik and Cloudflare

## Prerequisites

1. **Traefik** configured with Cloudflare DNS challenge resolver
2. **Docker network** named `traefik` (or update in docker-compose.yml)
3. **Portainer network** access (or accessible via URL)
4. **Portainer API key** or username/password

## Quick Start

### 1. Create your environment file

```bash
cp .env.example .env
```

### 2. Edit `.env` with your actual values

```bash
# Generate a secret key
python -c "import secrets; print(secrets.token_hex(32))"
# OR
openssl rand -hex 32

# Edit .env
nano .env
```

Required settings:
- `PORTAINER_URL` - Your Portainer instance URL (e.g., https://portainer.example.com)
- `PORTAINER_API_KEY` - Generate in Portainer under Settings > API keys
- `WEB_USERNAME` / `WEB_PASSWORD` - Create strong credentials for PortainerBro
- `SECRET_KEY` - Use the generated secret key from above
- `DOMAIN` - Your subdomain (e.g., portainerbro.example.com)

### 3. Ensure required Docker networks exist

```bash
# Create Traefik network if it doesn't exist
docker network create traefik

# Check if your Portainer network exists and note the name
docker network ls | grep portainer
```

Update `docker-compose.yml` if your Portainer network has a different name.

### 4. Deploy the stack

```bash
docker-compose up -d
```

### 5. Verify deployment

```bash
# Check logs
docker logs -f portainerbro

# Test health
docker ps | grep portainerbro
```

### 6. Access the service

Navigate to `https://your-domain.example.com` and log in with your `WEB_USERNAME` and `WEB_PASSWORD`.

## Traefik Configuration Notes

The compose file includes labels for:

### Automatic HTTPS with Cloudflare
- Uses `websecure` entrypoint (443)
- Certificate resolver: `cloudflare` (ensure this matches your Traefik config)

### Security Headers
- HSTS enabled with 1-year max-age
- Frame protection (X-Frame-Options: DENY)
- XSS protection
- Content-Type sniffing prevention
- Strict referrer policy

### Rate Limiting
- **Traefik level**: 100 requests/minute average, 50 burst
- **Application level**: 200/day, 50/hour default
  - API stacks: 30/minute
  - Redeploy endpoints: 10/minute

### Optional IP Whitelisting

Uncomment and configure in `docker-compose.yml`:

```yaml
- "traefik.http.routers.portainerbro.middlewares=portainerbro-ipwhitelist"
- "traefik.http.middlewares.portainerbro-ipwhitelist.ipwhitelist.sourcerange=YOUR_IP/32,10.0.0.0/8"
```

## Traefik Configuration Example

Ensure your Traefik setup includes:

```yaml
# traefik.yml or docker-compose labels
certificatesResolvers:
  cloudflare:
    acme:
      email: your-email@example.com
      storage: /letsencrypt/acme.json
      dnsChallenge:
        provider: cloudflare
        delayBeforeCheck: 0
        resolvers:
          - 1.1.1.1:53
          - 1.0.0.1:53

entryPoints:
  websecure:
    address: ":443"
    http:
      tls:
        certResolver: cloudflare
```

And environment variables for Cloudflare:

```bash
CF_API_EMAIL=your-cloudflare-email@example.com
CF_API_KEY=your-cloudflare-api-key
# OR for API token (recommended):
CF_DNS_API_TOKEN=your-cloudflare-dns-api-token
```

## Cloudflare Setup

1. **DNS Record**: Create an A/CNAME record pointing to your server
2. **Proxy Status**: 
   - **Orange cloud (proxied)**: Recommended - Cloudflare provides DDoS protection
   - **Grey cloud (DNS only)**: Direct connection
3. **SSL/TLS Mode**: Set to "Full (strict)" in Cloudflare dashboard

## Troubleshooting

### Certificate not working
- Verify Cloudflare API credentials in Traefik
- Check Traefik logs: `docker logs traefik`
- Ensure DNS propagation is complete

### Can't reach PortainerBro
- Verify network connectivity: `docker network inspect traefik`
- Check if service is running: `docker ps | grep portainerbro`
- Review logs: `docker logs portainerbro`

### Can't reach Portainer from PortainerBro
- Verify `PORTAINER_URL` is correct
- If using Docker network, ensure both are on same network
- Test: `docker exec portainerbro curl -k https://portainer:9443`

### Authentication failures
- Double-check `PORTAINER_API_KEY` is valid
- Try username/password method instead
- Check Portainer logs for authentication errors

## Security Best Practices

1. **Use strong passwords** for `WEB_PASSWORD`
2. **Rotate credentials** regularly
3. **Enable IP whitelisting** if possible
4. **Monitor logs** for suspicious activity
5. **Keep dependencies updated** - rebuild container periodically
6. **Use Portainer API keys** instead of username/password (more secure)
7. **Restrict Portainer API key permissions** to only what's needed

## API Usage

### List stacks
```bash
curl -u admin:your_password https://portainerbro.example.com/api/stacks
```

### Redeploy a stack
```bash
curl -X POST -u admin:your_password https://portainerbro.example.com/api/redeploy/123
```

### Example with webhooks (from CI/CD)
```bash
#!/bin/bash
# In your deployment pipeline
STACK_ID=123
curl -X POST \
  -u "$PORTAINERBRO_USER:$PORTAINERBRO_PASS" \
  https://portainerbro.example.com/api/redeploy/$STACK_ID
```

## Updating PortainerBro

```bash
# Pull latest changes
git pull

# Rebuild and restart
docker-compose build --no-cache
docker-compose up -d

# Clean up old images
docker image prune -f
```
