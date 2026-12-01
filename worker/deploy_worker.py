#!/usr/bin/env python3
"""Deploy the tanin-rules worker WITH its bindings (KV config store +
CFG_PATH secret), via the custom.cloudflare connection (cf.py).

History: the old version attached tanin.ipv64.net (abandoned 2026-11-29)
and carried no bindings; using it would wipe the managed-config route.
Secrets are read from local dotfiles that are never pushed to GitHub:
  .kv_ns_id        - KV namespace id for the config store
  .cfg_path_secret - the secret URL path of the managed Loon config
"""
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path.home() / "workspace/custom-connectors/custom.cloudflare/bin"))
from cf import api  # noqa: E402

ACCOUNT = "19aead01705ef17e7482a40dd2cebb6f"
SCRIPT_NAME = "tanin-rules"
HERE = Path(__file__).parent


def main() -> int:
    ns_id = (HERE / ".kv_ns_id").read_text().strip()
    cfg_path = (HERE / ".cfg_path_secret").read_text().strip()
    worker_src = (HERE / "worker.js").read_bytes()

    boundary = "----muse" + uuid.uuid4().hex
    metadata = json.dumps({
        "main_module": "worker.js",
        "compatibility_date": "2024-11-01",
        "bindings": [
            {"name": "CFG", "type": "kv_namespace", "namespace_id": ns_id},
            {"name": "CFG_PATH", "type": "secret_text", "text": cfg_path},
        ],
    })

    def part(name, content_type, data, filename=None):
        disp = f'Content-Disposition: form-data; name="{name}"'
        if filename:
            disp += f'; filename="{filename}"'
        return (f"--{boundary}\r\n{disp}\r\nContent-Type: {content_type}\r\n\r\n").encode() + data + b"\r\n"

    body = (part("metadata", "application/json", metadata.encode())
            + part("worker.js", "application/javascript+module", worker_src, filename="worker.js")
            + f"--{boundary}--\r\n".encode())
    out = api("PUT", f"/accounts/{ACCOUNT}/workers/scripts/{SCRIPT_NAME}", body,
              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    print("worker 部署 success:", out.get("success"), "errors:", out.get("errors"))
    return 0 if out.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
