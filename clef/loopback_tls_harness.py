#!/usr/bin/env python3
"""Hermetic Loopback TLS 1.3 Fault Server & Test Runner for Fidelity.CloudEdge #1 (Cycle 2).

Generates an ephemeral self-signed CA + localhost leaf certificate via OpenSSL,
prepares 0600 / 0644 / 01600 (sticky) / symlink credential fixtures plus a
hermetic $HOME/.config/clef-cloud/credentials file and a payload-tampered .opcat
copy (unchanged header, flipped body byte), starts a local HTTPS server, runs
Fidelity.CloudEdge.Tests (plus Tier 2 CLOUDFLARE_API_TOKEN env verification),
and verifies server-side request count invariants.
"""

import http.server
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlparse


class FaultState:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = {}
        self.total_requests = 0

    def bump(self, key: str) -> int:
        with self.lock:
            self.total_requests += 1
            self.counts[key] = self.counts.get(key, 0) + 1
            return self.counts[key]


def make_handler(state: FaultState):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def send_json(self, status: int, obj, extra_headers=None):
            raw = json.dumps(obj).encode("utf-8")
            self.send_raw(status, raw, "application/json", extra_headers)

        def send_raw(self, status: int, raw: bytes, content_type="application/json", extra_headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            # 1. D1 database list fixtures (positive 2-page, empty-page, start-at-page-2, max-items)
            if path.endswith("/d1/database"):
                page = int(qs.get("page", ["1"])[0])
                if "/accounts/acct-empty-page/" in path:
                    state.bump(f"d1_empty_page_{page}")
                    if page == 1:
                        self.send_json(200, {
                            "success": True, "errors": [], "messages": [],
                            "result": [{"uuid": "ep-1", "name": "only-db"}],
                            "result_info": {"page": 1, "per_page": 1, "count": 1},
                        })
                    else:
                        self.send_json(200, {
                            "success": True, "errors": [], "messages": [],
                            "result": [],
                            "result_info": {"page": 2, "per_page": 1, "count": 0},
                        })
                    return

                if "/accounts/acct-stalled-page/" in path:
                    state.bump("d1_stalled_page")
                    self.send_json(200, {
                        "success": True, "errors": [], "messages": [],
                        "result": [{"uuid": "stall-1", "name": "stuck-db"}],
                        "result_info": {"page": 1, "per_page": 1, "total_pages": 2, "count": 1, "total_count": 2},
                    })
                    return

                if "/accounts/acct-start-p2/" in path:
                    state.bump(f"d1_start_p2_page_{page}")
                    self.send_json(200, {
                        "success": True, "errors": [], "messages": [],
                        "result": [{"uuid": "d1-uuid-0003", "name": "gamma-db"}],
                        "result_info": {"page": page, "per_page": 2, "total_pages": 2, "count": 1, "total_count": 3},
                    })
                    return

                if "/accounts/acct-max-items/" in path:
                    state.bump(f"d1_max_items_page_{page}")
                    self.send_json(200, {
                        "success": True, "errors": [], "messages": [],
                        "result": [
                            {"uuid": "d1-uuid-0001", "name": "alpha-db"},
                            {"uuid": "d1-uuid-0002", "name": "beta-db"},
                        ],
                        "result_info": {"page": 1, "per_page": 2, "total_pages": 2, "count": 2, "total_count": 3},
                    })
                    return

                state.bump(f"d1_page_{page}")
                if page == 1:
                    self.send_json(200, {
                        "success": True, "errors": [], "messages": [],
                        "result": [
                            {"uuid": "d1-uuid-0001", "name": "alpha-db", "version": "production", "read_replication": {"mode": "auto"}},
                            {"uuid": "d1-uuid-0002", "name": "beta-db", "version": "production", "read_replication": {"mode": "disabled"}},
                        ],
                        "result_info": {"page": 1, "per_page": 2, "total_pages": 2, "count": 2, "total_count": 3},
                    })
                else:
                    self.send_json(200, {
                        "success": True, "errors": [], "messages": [],
                        "result": [{"uuid": "d1-uuid-0003", "name": "gamma-db", "version": "production"}],
                        "result_info": {"page": 2, "per_page": 2, "total_pages": 2, "count": 1, "total_count": 3},
                    })
                return

            # 2. Live x-sensitive send-path route (op 385 or any op with acct-sens-live or token query)
            if "acct-sens-live" in path or "token" in qs:
                state.bump("live_x_sensitive_route")
                self.send_json(200, {
                    "success": True, "errors": [], "messages": [],
                    "result": {"ok": True},
                })
                return

            # 3. Envelope faults
            if path == "/client/v4/fault/200-success-false":
                state.bump("fault_200_success_false")
                self.send_json(200, {"success": False, "errors": [{"code": 10000, "message": "Injected logical failure on HTTP 200"}], "messages": [], "result": None})
                return
            if path == "/client/v4/fault/200-missing-success":
                state.bump("fault_200_missing_success")
                self.send_json(200, {"result": []})
                return
            if path == "/client/v4/fault/200-non-bool-success":
                state.bump("fault_200_non_bool_success")
                self.send_json(200, {"success": "yes", "result": []})
                return
            if path == "/client/v4/fault/200-malformed-json":
                state.bump("fault_200_malformed_json")
                self.send_raw(200, b'{"success": true, "result": [BROKEN')
                return

            # 4. Retry faults
            if path == "/client/v4/fault/429-once":
                n = state.bump("fault_429_once")
                if n == 1:
                    self.send_json(429, {"success": False, "errors": [{"code": 429, "message": "Slow down"}]}, extra_headers={"Retry-After": "1"})
                else:
                    self.send_json(200, {"success": True, "errors": [], "messages": [], "result": {"ok": True}})
                return
            if path == "/client/v4/fault/429-always":
                state.bump("fault_429_always")
                self.send_json(429, {"success": False, "errors": [{"code": 429, "message": "Persistent rate limit"}]}, extra_headers={"Retry-After": "1"})
                return
            if path == "/client/v4/fault/503-get-once":
                n = state.bump("fault_503_get_once")
                if n == 1:
                    self.send_json(503, {"success": False, "errors": [{"code": 503, "message": "Transient 503"}]})
                else:
                    self.send_json(200, {"success": True, "errors": [], "messages": [], "result": {"recovered": True}})
                return

            # 5. Repeated cursor fault
            if "acct-repeat-cursor" in path:
                state.bump("fault_repeat_cursor")
                self.send_json(200, {
                    "success": True, "errors": [], "messages": [],
                    "result": {"buckets": [{"name": "stuck-bucket"}]},
                    "result_info": {"cursor": "STUCK_CURSOR_TOKEN_XYZ", "per_page": 1},
                })
                return

            state.bump(f"unexpected:{path}")
            self.send_json(500, {"success": False, "errors": [{"code": 500, "message": f"Unexpected path {path}"}]})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length > 0:
                _ = self.rfile.read(length)
            parsed = urlparse(self.path)
            path = parsed.path

            if path.endswith("/d1/database/db1/query"):
                state.bump("d1_query_post_503")
                self.send_json(503, {"success": False, "errors": [{"code": 503, "message": "Service temporarily unavailable"}]})
                return
            if "acct-sens-live" in path or "token" in parse_qs(parsed.query):
                state.bump("live_x_sensitive_route")
                self.send_json(200, {"success": True, "errors": [], "messages": [], "result": {"ok": True}})
                return

            state.bump(f"unexpected_post:{path}")
            self.send_json(500, {"success": False, "errors": [{"code": 500, "message": f"Unexpected POST {path}"}]})

        def do_PUT(self):
            self.do_POST()

        def do_PATCH(self):
            self.do_POST()

        def do_DELETE(self):
            self.do_GET()

    return Handler


def generate_ephemeral_certs(tmpdir: str):
    ca_key = os.path.join(tmpdir, "ca.key")
    ca_pem = os.path.join(tmpdir, "ca.pem")
    srv_key = os.path.join(tmpdir, "srv.key")
    srv_csr = os.path.join(tmpdir, "srv.csr")
    srv_pem = os.path.join(tmpdir, "srv.pem")
    ext_cfg = os.path.join(tmpdir, "ext.cnf")

    with open(ext_cfg, "w") as f:
        f.write("subjectAltName=IP:127.0.0.1,DNS:localhost\n")

    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
         "-keyout", ca_key, "-out", ca_pem, "-days", "1", "-subj", "/CN=CloudEdgeTestCA"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["openssl", "req", "-newkey", "rsa:2048", "-nodes",
         "-keyout", srv_key, "-out", srv_csr, "-subj", "/CN=localhost"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["openssl", "x509", "-req", "-in", srv_csr, "-CA", ca_pem, "-CAkey", ca_key,
         "-CAcreateserial", "-out", srv_pem, "-days", "1", "-extfile", ext_cfg],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return ca_pem, srv_pem, srv_key


def main():
    if len(sys.argv) < 3:
        print("Usage: loopback_tls_harness.py <Fidelity.CloudEdge.Tests binary> <cloudflare.opcat>", file=sys.stderr)
        sys.exit(2)

    test_bin = sys.argv[1]
    opcat_path = sys.argv[2]

    with tempfile.TemporaryDirectory(prefix="cloudedge-tls-test-") as tmpdir:
        ca_pem, srv_pem, srv_key = generate_ephemeral_certs(tmpdir)

        # Tampered .opcat copy: identical 476-byte header, 1 flipped byte in payload body!
        tampered_opcat = os.path.join(tmpdir, "tampered.opcat")
        shutil.copyfile(opcat_path, tampered_opcat)
        with open(tampered_opcat, "r+b") as tf:
            tf.seek(4096)
            b = tf.read(1)
            tf.seek(4096)
            tf.write(bytes([b[0] ^ 0xFF]))

        # Hermetic HOME with default ~/.config/clef-cloud/credentials (0600)
        fake_home = os.path.join(tmpdir, "home")
        cfg_dir = os.path.join(fake_home, ".config", "clef-cloud")
        os.makedirs(cfg_dir, mode=0o700, exist_ok=True)
        home_cred = os.path.join(cfg_dir, "credentials")
        with open(home_cred, "w") as f:
            f.write("CLOUDFLARE_API_TOKEN=home-default-0600-token\n")
        os.chmod(home_cred, 0o600)

        cred_good = os.path.join(tmpdir, "cred_0600")
        with open(cred_good, "w") as f:
            f.write("# Test credentials\nCLOUDFLARE_API_TOKEN=file-secret-0600-token\n")
        os.chmod(cred_good, 0o600)

        cred_bad = os.path.join(tmpdir, "cred_0644")
        with open(cred_bad, "w") as f:
            f.write("CLOUDFLARE_API_TOKEN=insecure-token\n")
        os.chmod(cred_bad, 0o644)

        cred_sticky = os.path.join(tmpdir, "cred_01600")
        with open(cred_sticky, "w") as f:
            f.write("CLOUDFLARE_API_TOKEN=sticky-bit-token\n")
        os.chmod(cred_sticky, 0o1600)

        cred_sym = os.path.join(tmpdir, "cred_symlink")
        os.symlink(cred_good, cred_sym)

        state = FaultState()
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
        port = httpd.server_address[1]
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=srv_pem, keyfile=srv_key)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)

        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            base_url = f"https://localhost:{port}/client/v4"
            clean_env = dict(os.environ)
            clean_env.pop("CLOUDFLARE_API_TOKEN", None)
            clean_env["HOME"] = fake_home
            clean_env["CLOUDEDGE_TEST_ENV_TOKEN"] = "env-override-token-777"

            t0 = time.monotonic()
            proc = subprocess.run(
                [
                    test_bin,
                    "--opcat", opcat_path,
                    "--tampered-opcat", tampered_opcat,
                    "--ca", ca_pem,
                    "--base-url", base_url,
                    "--cred-good", cred_good,
                    "--cred-bad", cred_bad,
                    "--cred-sticky", cred_sticky,
                    "--cred-sym", cred_sym,
                ],
                text=True,
                capture_output=True,
                env=clean_env,
            )
            # Also verify Tier 2 CLOUDFLARE_API_TOKEN precedence directly
            tier2_env = dict(clean_env)
            tier2_env["CLOUDFLARE_API_TOKEN"] = "tier2-cf-api-token-999"
            proc_t2 = subprocess.run(
                [test_bin, "--check-tier2-env"],
                text=True,
                capture_output=True,
                env=tier2_env,
            )
            elapsed = time.monotonic() - t0
            print(proc.stdout, end="")
            print(proc_t2.stdout, end="")
            if proc.stderr:
                print(proc.stderr, end="", file=sys.stderr)
            if proc_t2.stderr:
                print(proc_t2.stderr, end="", file=sys.stderr)

            unexpected = {k: v for k, v in state.counts.items() if k.startswith("unexpected")}
            print(f"SERVER_COUNTS elapsed={elapsed:.3f}s counts={json.dumps(state.counts, sort_keys=True)}")
            srv_ok = (
                len(unexpected) == 0
                and state.counts.get("d1_page_1") == 1
                and state.counts.get("d1_page_2") == 1
                and state.counts.get("d1_start_p2_page_2") == 1
                and state.counts.get("d1_start_p2_page_1", 0) == 0
                and state.counts.get("d1_stalled_page") == 2
                and state.counts.get("d1_max_items_page_1") == 1
                and state.counts.get("d1_max_items_page_2", 0) == 0
                and state.counts.get("d1_empty_page_1") == 1
                and state.counts.get("d1_empty_page_2") == 1
                and state.counts.get("live_x_sensitive_route") == 1
                and state.counts.get("fault_429_once") == 2
                and state.counts.get("fault_429_always") == 5
                and state.counts.get("fault_503_get_once") == 2
                and state.counts.get("d1_query_post_503") == 1
                and state.counts.get("fault_repeat_cursor") == 2
            )
            if not srv_ok:
                print(f"FAIL server_side_invariants: unexpected={unexpected} counts={state.counts}", file=sys.stderr)
                sys.exit(1)
            sys.exit(0 if (proc.returncode == 0 and proc_t2.returncode == 0) else 1)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    main()
