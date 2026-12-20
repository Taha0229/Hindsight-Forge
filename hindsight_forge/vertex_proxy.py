"""A local proxy between Claude Code in Harbor's task containers and Claude on Vertex AI.

The containers get only the proxy's address and a key made for this run: Claude Code runs with
CLAUDE_CODE_USE_VERTEX=1, CLAUDE_CODE_SKIP_VERTEX_AUTH=1 and ANTHROPIC_VERTEX_BASE_URL pointing here.
The proxy checks the key, adds a fresh access token from the host's application-default credentials
and forwards the request to Vertex. The credentials never enter a container, and the proxy forwards
only Anthropic model calls in the configured project and location.

It listens on the host's Docker bridge address (HF_VERTEX_PROXY_HOST), which containers reach but
other machines don't.

Standalone, for a Harbor job outside the pipeline (a reference run on a benchmark):
    python -m hindsight_forge.vertex_proxy -- harbor run -d swebenchpro@1.0 -i TASK -a claude-code ...
runs the command with the proxy up and the Vertex settings added as `--ae` agent variables.
"""

import contextlib
import hmac
import logging
import os
import secrets
import subprocess
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import google.auth
import httpx
from google.auth.transport.requests import Request

from hindsight_forge.config import HAIKU, VERTEX_LOCATION, VERTEX_PROXY_HOST

logger = logging.getLogger(__name__)

KEY_HEADER = "x-hf-proxy-key"
# Not forwarded either way: hop-by-hop headers, the length and encoding (the body is re-streamed
# decoded) and any credentials the client sent.
_DROP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
         "transfer-encoding", "upgrade", "host", "content-length", "content-encoding", "accept-encoding",
         "authorization", "x-api-key", KEY_HEADER}
# Variables that would give a container Anthropic credentials of its own.
ANTHROPIC_CREDENTIALS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_FORCE_OAUTH")


class _Token:
    """A fresh access token from the application-default credentials, refreshed when it expires."""

    def __init__(self) -> None:
        self._credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        self._lock = threading.Lock()

    def get(self) -> str:
        with self._lock:
            if not self._credentials.valid:
                self._credentials.refresh(Request())
            return self._credentials.token


def vertex_endpoint(location: str) -> str:
    return "https://aiplatform.googleapis.com" if location == "global" else f"https://{location}-aiplatform.googleapis.com"


@dataclass
class VertexProxy:
    base_url: str  # what Claude Code takes as ANTHROPIC_VERTEX_BASE_URL
    key: str
    project: str
    location: str

    def claude_code_env(self) -> dict[str, str]:
        """Claude Code's settings for Vertex through this proxy."""
        return {
            "CLAUDE_CODE_USE_VERTEX": "1",
            "CLAUDE_CODE_SKIP_VERTEX_AUTH": "1",
            "ANTHROPIC_VERTEX_BASE_URL": self.base_url,
            "ANTHROPIC_VERTEX_PROJECT_ID": self.project,
            "CLOUD_ML_REGION": self.location,
            "ANTHROPIC_CUSTOM_HEADERS": f"{KEY_HEADER}: {self.key}",
            # Claude Code's background calls use the Haiku alias; point it at a model Vertex serves.
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": HAIKU,
            "ANTHROPIC_SMALL_FAST_MODEL": HAIKU,
        }

    def harbor_args(self) -> list[str]:
        """`harbor run` arguments: the settings as agent variables; no Anthropic key is needed."""
        return [arg for name, value in self.claude_code_env().items() for arg in ("--ae", f"{name}={value}")] + \
            ["--skip-credential-checks"]


def _handler(proxy: VertexProxy, token: _Token, client: httpx.Client) -> type[BaseHTTPRequestHandler]:
    allowed = f"/v1/projects/{proxy.project}/locations/{proxy.location}/publishers/anthropic/models/"
    upstream = vertex_endpoint(proxy.location)

    class Handler(BaseHTTPRequestHandler):
        # HTTP/1.0: the body ends when the connection closes, so streamed answers pass through as they come.
        protocol_version = "HTTP/1.0"

        def log_message(self, format: str, *args) -> None:
            logger.debug("vertex proxy: " + format, *args)

        def _forward(self) -> None:
            if not hmac.compare_digest(self.headers.get(KEY_HEADER, ""), proxy.key):
                self.send_error(403, "missing or wrong proxy key")
                return
            if not self.path.startswith(allowed):
                self.send_error(403, "only Anthropic model calls in the configured project and location")
                return
            length = int(self.headers.get("content-length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in _DROP}
            headers["authorization"] = f"Bearer {token.get()}"
            try:
                with client.stream(self.command, upstream + self.path, headers=headers, content=body) as reply:
                    self.send_response(reply.status_code)
                    for name, value in reply.headers.items():
                        if name.lower() not in _DROP:
                            self.send_header(name, value)
                    self.end_headers()
                    for chunk in reply.iter_bytes():
                        self.wfile.write(chunk)
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except httpx.HTTPError as e:
                logger.warning(f"vertex proxy: {type(e).__name__}: {e}")
                with contextlib.suppress(Exception):
                    self.send_error(502, f"{type(e).__name__}")

        do_POST = do_GET = _forward

    return Handler


@contextlib.contextmanager
def vertex_proxy(project: str | None = None, location: str = VERTEX_LOCATION,
                 host: str = VERTEX_PROXY_HOST) -> Iterator[VertexProxy]:
    """The proxy, listening on `host` at a free port while the block runs."""
    if project is None:
        from hindsight_forge.llm import vertex_project

        project = vertex_project()
    token = _Token()
    token.get()  # fail now, not inside a trial, if the credentials have expired
    proxy = VertexProxy(base_url="", key=secrets.token_urlsafe(24), project=project, location=location)
    client = httpx.Client(timeout=httpx.Timeout(900.0, connect=30.0))
    server = ThreadingHTTPServer((host, 0), _handler(proxy, token, client))
    server.daemon_threads = True
    proxy.base_url = f"http://{host}:{server.server_address[1]}/v1"
    threading.Thread(target=server.serve_forever, name="vertex-proxy", daemon=True).start()
    logger.info(f"Vertex proxy for Claude Code on {proxy.base_url} (project {project}, location {location})")
    try:
        yield proxy
    finally:
        server.shutdown()
        server.server_close()
        client.close()


def without_anthropic_credentials(env: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in env.items() if k not in ANTHROPIC_CREDENTIALS}


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        print(__doc__)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(name)s - %(message)s")
    with vertex_proxy() as proxy:
        command = args + (proxy.harbor_args() if os.path.basename(args[0]) == "harbor" and "run" in args else [])
        return subprocess.run(command, env=without_anthropic_credentials(dict(os.environ)), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
