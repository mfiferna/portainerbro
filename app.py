import json
import os
import logging
from datetime import datetime, timedelta
from functools import wraps
from threading import Lock
from typing import Any, Dict, List, Optional

from flask import Flask, jsonify, redirect, render_template_string, request, url_for, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import requests
import secrets

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"
)

def get_env_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.lower() in {"true", "1", "yes", "y"}

PORTAINER_URL = os.environ.get("PORTAINER_URL", "http://portainer:9443")
PORTAINER_API_KEY = os.environ.get("PORTAINER_API_KEY")
PORTAINER_USERNAME = os.environ.get("PORTAINER_USERNAME")
PORTAINER_PASSWORD = os.environ.get("PORTAINER_PASSWORD")
VERIFY_SSL = get_env_bool("VERIFY_SSL", default=True)

WEB_USERNAME = os.environ.get("WEB_USERNAME")
WEB_PASSWORD = os.environ.get("WEB_PASSWORD")

def require_basic_auth(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if WEB_USERNAME and WEB_PASSWORD:
            auth = request.authorization
            if not auth or not (auth.username == WEB_USERNAME and auth.password == WEB_PASSWORD):
                return ("Unauthorized", 401, {"WWW-Authenticate": "Basic realm='Login Required'"})
        return func(*args, **kwargs)
    return wrapper

def portainer_headers() -> Dict[str, str]:
    if PORTAINER_API_KEY:
        return {"X-API-Key": PORTAINER_API_KEY}
    return {}

_jwt_token: Optional[str] = None
_jwt_expiry: Optional[datetime] = None
_jwt_lock = Lock()

def get_jwt() -> Optional[str]:
    global _jwt_token, _jwt_expiry

    if not PORTAINER_USERNAME or not PORTAINER_PASSWORD:
        return None

    with _jwt_lock:
        if _jwt_token and _jwt_expiry and datetime.now() < _jwt_expiry:
            return _jwt_token

        try:
            logger.info("Fetching new JWT token from Portainer")
            resp = requests.post(
                f"{PORTAINER_URL}/api/auth",
                json={"username": PORTAINER_USERNAME, "password": PORTAINER_PASSWORD},
                verify=VERIFY_SSL,
                timeout=10,
            )
            resp.raise_for_status()
            token = resp.json().get("jwt")
            if token:
                _jwt_token = token
                _jwt_expiry = datetime.now() + timedelta(hours=7, minutes=30)
                logger.info("Successfully obtained JWT token")
                return token
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to obtain JWT token: {e}")
        except Exception as e:
            logger.error(f"Unexpected error obtaining JWT token: {e}")
    return None

def auth_headers() -> Dict[str, str]:
    headers = portainer_headers()
    if not headers:
        token = get_jwt()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers

def generate_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]

def validate_csrf_token(token: Optional[str]) -> bool:
    return token is not None and token == session.get("csrf_token")

def fetch_stacks() -> List[Dict[str, Any]]:
    url = f"{PORTAINER_URL}/api/stacks"
    resp = requests.get(url, headers=auth_headers(), verify=VERIFY_SSL, timeout=15)
    resp.raise_for_status()
    return resp.json()

def fetch_stack(stack_id: int) -> Dict[str, Any]:
    url = f"{PORTAINER_URL}/api/stacks/{stack_id}"
    resp = requests.get(url, headers=auth_headers(), verify=VERIFY_SSL, timeout=15)
    resp.raise_for_status()
    return resp.json()

def fetch_stack_file(stack_id: int) -> str:
    url = f"{PORTAINER_URL}/api/stacks/{stack_id}/file"
    resp = requests.get(url, headers=auth_headers(), verify=VERIFY_SSL, timeout=15)
    resp.raise_for_status()
    return resp.json().get("StackFileContent", "")

def find_stack_by_name(stack_name: str) -> Optional[Dict[str, Any]]:
    try:
        stacks = fetch_stacks()
        for stack in stacks:
            if stack.get("Name") == stack_name:
                return stack
        return None
    except Exception as e:
        logger.error(f"Failed to find stack by name '{stack_name}': {e}")
        return None

def redeploy_git_stack(stack_id: int, endpoint_id: int) -> requests.Response:
    url = f"{PORTAINER_URL}/api/stacks/{stack_id}/git/redeploy"
    resp = requests.put(
        url,
        params={"endpointId": endpoint_id},
        headers=auth_headers(),
        json={},
        verify=VERIFY_SSL,
        timeout=30,
    )
    return resp

def redeploy_compose_stack(stack_id: int, endpoint_id: int) -> requests.Response:
    stack = fetch_stack(stack_id)
    stack_file = fetch_stack_file(stack_id)
    payload: Dict[str, Any] = {
        "StackFileContent": stack_file,
        "Env": stack.get("Env") or [],
        "Prune": False,
        "PullImage": True,
    }
    url = f"{PORTAINER_URL}/api/stacks/{stack_id}"
    resp = requests.put(
        url,
        params={"endpointId": endpoint_id},
        headers=auth_headers(),
        json=payload,
        verify=VERIFY_SSL,
        timeout=60,
    )
    return resp

def _redeploy_stack_logic(stack: Dict[str, Any]) -> tuple:
    """Execute redeploy for a stack. Returns (response_dict, http_status_code)."""
    stack_id = stack.get("Id")
    endpoint_id = stack.get("EndpointId")

    if not endpoint_id:
        logger.warning(f"Stack {stack_id} missing EndpointId")
        return {"error": f"Stack {stack_id} does not have an associated endpoint"}, 400

    stack_type = "git" if stack.get("GitConfig") else "compose"
    logger.info(f"Redeploying {stack_type} stack {stack_id} on endpoint {endpoint_id}")

    try:
        if stack.get("GitConfig"):
            resp = redeploy_git_stack(stack_id, endpoint_id)
        else:
            resp = redeploy_compose_stack(stack_id, endpoint_id)
    except requests.exceptions.RequestException as e:
        logger.error(f"Redeploy request failed for stack {stack_id}: {e}")
        return {"error": f"Redeploy request failed: {str(e)}"}, 502
    except Exception as e:
        logger.error(f"Unexpected error during redeploy of stack {stack_id}: {e}")
        return {"error": f"Redeploy request failed: {str(e)}"}, 500

    try:
        data = resp.json() if resp.content else {}
    except Exception:
        data = {"message": resp.text}

    if resp.status_code < 400:
        logger.info(f"Successfully redeployed stack {stack_id}")
        return {"status": resp.status_code, "data": data}, 200
    else:
        logger.warning(f"Redeploy of stack {stack_id} returned status {resp.status_code}")
        return {"error": f"Portainer returned {resp.status_code}", "data": data}, 502


@app.route("/health")
def health():
    """Unauthenticated health check endpoint for container orchestrators."""
    return jsonify({"status": "ok"})


@app.route("/api/stacks", methods=["GET"])
@require_basic_auth
@limiter.limit("30 per minute")
def api_list_stacks():
    try:
        stacks = fetch_stacks()
        logger.info(f"Successfully listed {len(stacks)} stacks")
    except requests.exceptions.RequestException as e:
        logger.error(f"Request error fetching stacks: {e}")
        return jsonify({"error": f"Failed to communicate with Portainer: {str(e)}"}), 502
    except Exception as e:
        logger.error(f"Unexpected error listing stacks: {e}")
        return jsonify({"error": str(e)}), 500
    return jsonify(stacks)


@app.route("/api/redeploy/<int:stack_id>", methods=["POST"])
@require_basic_auth
@limiter.limit("10 per minute")
def api_redeploy(stack_id: int):
    logger.info(f"API redeploy request for stack {stack_id}")
    try:
        stack = fetch_stack(stack_id)
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to fetch stack {stack_id}: {e}")
        return jsonify({"error": f"Failed to fetch stack {stack_id}: {str(e)}"}), 502
    except Exception as e:
        logger.error(f"Unexpected error fetching stack {stack_id}: {e}")
        return jsonify({"error": f"Failed to fetch stack {stack_id}: {str(e)}"}), 500

    result, status_code = _redeploy_stack_logic(stack)
    return jsonify(result), status_code


@app.route("/api/redeploy/name/<stack_name>", methods=["POST"])
@require_basic_auth
@limiter.limit("10 per minute")
def api_redeploy_by_name(stack_name: str):
    logger.info(f"API redeploy request for stack name '{stack_name}'")
    stack = find_stack_by_name(stack_name)
    if not stack:
        logger.warning(f"Stack with name '{stack_name}' not found")
        return jsonify({"error": f"Stack '{stack_name}' not found"}), 404
    result, status_code = _redeploy_stack_logic(stack)
    return jsonify(result), status_code


@app.route("/redeploy/<int:stack_id>", methods=["POST"])
@require_basic_auth
@limiter.limit("10 per minute")
def web_redeploy(stack_id: int):
    csrf_token = request.form.get("csrf_token")
    if not validate_csrf_token(csrf_token):
        logger.warning(f"CSRF validation failed for stack {stack_id} redeploy")
        return redirect(url_for("index", msg="Security validation failed. Please try again."))

    try:
        stack = fetch_stack(stack_id)
    except Exception as e:
        return redirect(url_for("index", msg=f"Error: {e}"))

    result, _ = _redeploy_stack_logic(stack)
    if result.get("error"):
        msg = f"Error: {result['error']}"
    else:
        msg = f"Redeploy triggered (Portainer status {result.get('status', 'N/A')})"
    return redirect(url_for("index", msg=msg))


@app.route("/redeploy/name/<stack_name>", methods=["POST"])
@require_basic_auth
@limiter.limit("10 per minute")
def web_redeploy_by_name(stack_name: str):
    csrf_token = request.form.get("csrf_token")
    if not validate_csrf_token(csrf_token):
        logger.warning(f"CSRF validation failed for stack '{stack_name}' redeploy")
        return redirect(url_for("index", msg="Security validation failed. Please try again."))

    stack = find_stack_by_name(stack_name)
    if not stack:
        return redirect(url_for("index", msg=f"Error: Stack '{stack_name}' not found"))

    result, _ = _redeploy_stack_logic(stack)
    if result.get("error"):
        msg = f"Error: {result['error']}"
    else:
        msg = f"Redeploy triggered for '{stack_name}' (Portainer status {result.get('status', 'N/A')})"
    return redirect(url_for("index", msg=msg))


TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Portainer Stack Redeployer</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 40px; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
    th { background-color: #f2f2f2; }
    tr:nth-child(even) { background-color: #f9f9f9; }
    .message { padding: 10px; margin-bottom: 20px; background-color: #eef; border: 1px solid #99c; }
    button { cursor: pointer; padding: 5px 10px; }
  </style>
</head>
<body>
  <h1>Portainer Stacks</h1>
  {% if message %}
  <div class="message">{{ message }}</div>
  {% endif %}
  <table>
    <tr>
      <th>ID</th>
      <th>Name</th>
      <th>Type</th>
      <th>Endpoint</th>
      <th>Action</th>
    </tr>
    {% for stack in stacks %}
    <tr>
      <td>{{ stack['Id'] }}</td>
      <td>{{ stack.get('Name') or stack.get('Namespace') or ('Stack ' ~ stack['Id']) }}</td>
      <td>{% if stack.get('GitConfig') %}git{% else %}compose{% endif %}</td>
      <td>{{ stack['EndpointId'] }}</td>
      <td>
        <form action="{{ url_for('web_redeploy', stack_id=stack['Id']) }}" method="post" style="margin:0;">
          <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
          <button type="submit">Redeploy</button>
        </form>
      </td>
    </tr>
    {% endfor %}
  </table>
</body>
</html>
"""


@app.route("/")
@require_basic_auth
def index():
    message = request.args.get("msg")
    try:
        stacks = fetch_stacks()
    except Exception as e:
        return f"Failed to fetch stacks: {e}", 500
    stacks_sorted = sorted(stacks, key=lambda s: (s.get("Name") or str(s.get("Id", ""))))
    csrf_token = generate_csrf_token()
    return render_template_string(TEMPLATE, stacks=stacks_sorted, message=message, csrf_token=csrf_token)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
