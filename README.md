# Portainer Stack Redeployer

This repository contains a lightweight service designed to expose a secure
endpoint for redeploying Portainer stacks.  Many users of Portainer Community
Edition want the convenience of the Business Edition’s webhooks without
upgrading.  The service provided here bridges that gap by offering both a
minimal HTML UI and JSON API to trigger redeploys via the Portainer API.

## Features

- 🗒 **List stacks** – Fetches the list of available Portainer stacks using the
  `/api/stacks` endpoint【633196154420401†L182-L190】.
- 🔁 **Redeploy stacks** – Supports both compose‑based and git‑based stacks.  For
  compose stacks it retrieves the current stack definition and updates the
  configuration via `PUT /api/stacks/{id}?endpointId=...`.  For git stacks it
  uses the official `PUT /api/stacks/{id}/git/redeploy` endpoint【665897212597497†L169-L174】.
- 🔐 **Secure by default** – Protects its own endpoints with HTTP basic auth
  (optional) and uses Portainer API keys or JWT tokens for Portainer access.
- 🌐 **Simple UI** – A single HTML page lists stacks and presents a Redeploy
  button for each.
- 📦 **Dockerized** – Built on top of Python 3 and Flask with a small
  footprint.  See the included `Dockerfile`.

## Usage

### Build and run locally

You can build the container using Docker or Podman.  In development you may
also run the Flask app directly.

```bash
# clone this repository (omit if already present)
git clone <this repository>
cd portainer-redeploy

# build the container
docker build -t portainer-redeploy .

# run the container
docker run -d \
  -e PORTAINER_URL="https://your-portainer:9443" \
  -e PORTAINER_API_KEY="your_portainer_api_key" \
  -e WEB_USERNAME="admin" \
  -e WEB_PASSWORD="change-me" \
  -p 8080:5000 \
  --name portainer-redeploy \
  portainer-redeploy

# browse to http://localhost:8080 and log in using admin/change-me
```

### Configuration

The service is configured entirely via environment variables:

| Variable              | Description                                                                                                                                                     |
|----------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------| 
| `PORTAINER_URL`      | Base URL of your Portainer instance.  Use `https://...:9443` for modern installations.                                                                         |
| `PORTAINER_API_KEY`  | API key issued by Portainer for your account.  If omitted, `PORTAINER_USERNAME` and `PORTAINER_PASSWORD` can be used instead for JWT authentication.            |
| `PORTAINER_USERNAME` | (Optional) Portainer username used to obtain a JWT if no API key is provided.                                                                                  |
| `PORTAINER_PASSWORD` | (Optional) Portainer password used alongside `PORTAINER_USERNAME`.                                                                                             |
| `VERIFY_SSL`         | When set to `false` or `0`, the service will skip SSL verification when communicating with Portainer.  Defaults to `true`.                                      |
| `WEB_USERNAME`       | Username for HTTP basic authentication.  If not set, authentication for the service is disabled (not recommended in production).                                |
| `WEB_PASSWORD`       | Password for HTTP basic authentication.  Only used if `WEB_USERNAME` is set.                                                                                  |
| `PORT`               | Port where the Flask app listens when run directly (default `5000`).  Ignored when using gunicorn in the container.                                            |

## Endpoints

| Method | Path                              | Description                                                         |
|-------:|-----------------------------------|---------------------------------------------------------------------|
| GET    | `/`                              | Render an HTML page listing stacks with redeploy buttons.           |
| GET    | `/api/stacks`                    | Return the list of stacks from Portainer as JSON【633196154420401†L182-L190】.|
| POST   | `/redeploy/<stack_id>`           | Redeploy a stack via form submission (HTML) and redirect to `/`.    |
| POST   | `/api/redeploy/<stack_id>`       | Trigger a redeploy via API and return the result as JSON.           |

Basic authentication applies to all endpoints if `WEB_USERNAME` is set.  API
requests must include an `Authorization` header with matching credentials.

## How it works

1. **List stacks** – A call to `/api/stacks` (with the Portainer API key in the
   `X-API-Key` header) returns details for each stack.  The Portainer docs
   describe this endpoint【633196154420401†L182-L190】.
2. **Determine stack type** – Each stack object contains a `GitConfig` field;
   if present, the stack is backed by a git repository.  Otherwise it is a
   compose stack.
3. **Redeploy git stacks** – A `PUT` to `/api/stacks/{id}/git/redeploy` with
   `endpointId` set to the stack’s `EndpointId` triggers Portainer to pull the
   latest commit and restart the stack【665897212597497†L169-L174】.
4. **Redeploy compose stacks** – The service first fetches the current
   environment variables (`Env`) and compose file via `/api/stacks/{id}/file`.
   It then calls `PUT /api/stacks/{id}` with a payload containing the file,
   environment variables, and flags instructing Portainer to pull images and
   not to prune services【633196154420401†L182-L190】.

## Security considerations

* Always use HTTPS (`https://` and port 9443) when pointing `PORTAINER_URL` at
  your Portainer instance to protect credentials in transit.
* Generate a dedicated API key in Portainer for this service and assign only
  the minimal permissions necessary (typically admin or endpoint‑limited).
* Set `WEB_USERNAME` and `WEB_PASSWORD` so that only authorized users can
  access the UI and API.  Without these variables the service is publicly
  accessible.
* Use a reverse proxy or firewall to restrict access further if deploying in
  untrusted environments.

## Limitations

This service mirrors Portainer’s functionality.  It does not replace proper
CI/CD pipelines or Portainer’s own advanced features.  For compose stacks the
service must fetch the current stack configuration and send it back to
Portainer; if the stack definition is very large this may add overhead.

## License

This project is released under the MIT License.  See `LICENSE` for details.