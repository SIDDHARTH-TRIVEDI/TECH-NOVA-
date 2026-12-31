"""A stand-in for Google's sign-in, so the tests need no internet and no real account."""

import base64
import hashlib
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

CLIENT, SECRET = "test-client.apps.googleusercontent.com", "test-secret"


class FakeGoogle:
    def __init__(self):
        self.key = self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.person: dict = {}  # who is signed in to Google
        self.change: dict = {}  # claims to falsify
        self.codes: dict[str, dict] = {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self, status: int, body: dict, **headers):
                data = json.dumps(body).encode()
                self.send_response(status)
                for name, value in ({"Content-Type": "application/json", "Content-Length": str(len(data))} | headers).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urlsplit(self.path)
                if url.path == "/discovery":
                    self.answer(200, {"authorization_endpoint": fake.url + "/auth", "token_endpoint": fake.url + "/token", "jwks_uri": fake.url + "/certs"})
                elif url.path == "/certs":
                    self.answer(200, {"keys": [json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(fake.key.public_key())) | {"kid": "1", "use": "sig", "alg": "RS256"}]})
                else:
                    self.answer(303, {}, Location=fake.approve({k: v[0] for k, v in parse_qs(url.query).items()}))

            def do_POST(self):
                form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
                self.answer(*fake.exchange(form))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def approve(self, query: dict) -> str:
        """The person agrees, and the browser is sent back with a code."""
        assert query["client_id"] == CLIENT and query["response_type"] == "code" and query["scope"] == "openid email"
        assert query["code_challenge_method"] == "S256"
        code = secrets.token_hex(8)
        self.codes[code] = query
        return f"{query['redirect_uri']}?{urlencode({'state': query['state'], 'code': code})}"

    def exchange(self, form: dict) -> tuple[int, dict]:
        if (form.get("client_id"), form.get("client_secret")) != (CLIENT, SECRET):
            return 401, {"error": "invalid_client"}
        query = self.codes.pop(form.get("code"), None)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
        if not query or query["redirect_uri"] != form["redirect_uri"] or query["code_challenge"] != challenge:
            return 400, {"error": "invalid_grant"}
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT, "iat": now, "exp": now + 3600, "nonce": query["nonce"], "email_verified": True}
        return 200, {"id_token": jwt.encode(claims | self.person | self.change, self.signer, "RS256", headers={"kid": "1"})}
