"""Perbarui workflow n8n di container agar memakai mode 'headed'.

Login n8n punya rate limit agresif, jadi semua panggilan API dilakukan dalam
SATU sesi (cookie disimpan) dan dipecah seminimal mungkin.

Catatan API n8n 2.48.5:
- Respons selalu dibungkus `{"data": {...}}`.
- Update workflow memakai PATCH (bukan PUT).
- Aktivasi memakai POST /rest/workflows/:id/activate dengan body {versionId}.

Jalankan: python scripts/update_n8n_workflow_mode.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = "http://127.0.0.1:5678"
BASE_DIR = Path(__file__).resolve().parent.parent
WORKFLOW_FILE = BASE_DIR / "workflows" / "rs_surabaya_sentiment_workflow.json"
WF_ID = "f1EBci3dWGI9knqu"


def load_credentials() -> tuple[str, str]:
    env = {}
    for line in (BASE_DIR / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    email = env.get("N8N_BASIC_AUTH_USER") or env.get("N8N_USER") or ""
    password = env.get("N8N_BASIC_AUTH_PASSWORD") or env.get("N8N_PASSWORD") or ""
    return email, password


def unwrap(body: dict) -> dict:
    """n8n membungkus semua respons REST di dalam key `data`."""
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body


def main() -> int:
    email, password = load_credentials()
    if not email or not password:
        print("GAGAL: N8N_BASIC_AUTH_USER / N8N_BASIC_AUTH_PASSWORD kosong di .env")
        return 1
    print(f"n8n login sebagai: {email}")

    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def call(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
        url = BASE + path
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with opener.open(req, timeout=120) as r:
                raw = r.read().decode()
                try:
                    return r.status, json.loads(raw)
                except json.JSONDecodeError:
                    return r.status, {"_raw": raw[:500]}
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                return e.code, json.loads(raw)
            except json.JSONDecodeError:
                return e.code, {"_raw": raw[:500]}

    status, body = call(
        "POST", "/rest/login", {"emailOrLdapLoginId": email, "password": password}
    )
    print(f"login -> HTTP {status}")
    if status != 200:
        print("GAGAL login:", json.dumps(body, ensure_ascii=False)[:400])
        return 1

    # --- Siapkan nodes dari file repo (sumber kebenaran) ---
    wf_file = json.loads(WORKFLOW_FILE.read_text(encoding="utf-8"))
    nodes = wf_file.get("nodes", [])

    mode_found = None
    for node in nodes:
        if node.get("name") == "Picu Crawler":
            params = node["parameters"]
            body_str = params.get("jsonBody", "")
            body_str = body_str.replace('"mode": "headless"', '"mode": "headed"')
            params["jsonBody"] = body_str
            try:
                mode_found = json.loads(body_str).get("mode")
            except json.JSONDecodeError:
                mode_found = "?"
            print(f"Picu Crawler: mode di file repo = {mode_found}")

    if mode_found is None:
        print("GAGAL: node 'Picu Crawler' tidak ditemukan di file workflow.")
        return 1

    # --- Ambil workflow live ---
    status, cur_raw = call("GET", f"/rest/workflows/{WF_ID}")
    if status != 200:
        print(f"GAGAL ambil workflow: HTTP {status}")
        return 1
    cur = unwrap(cur_raw)
    was_active = bool(cur.get("active"))
    print(f"workflow aktif sekarang: {was_active}")

    # Cek mode yang sedang live
    for node in cur.get("nodes", []):
        if node.get("name") == "Picu Crawler":
            try:
                live_mode = json.loads(node["parameters"].get("jsonBody", "{}")).get("mode")
            except json.JSONDecodeError:
                live_mode = "?"
            print(f"Picu Crawler: mode LIVE sekarang = {live_mode}")

    # --- PATCH workflow ---
    payload = {
        "name": wf_file.get("name") or cur.get("name"),
        "nodes": nodes,
        "connections": wf_file.get("connections") or cur.get("connections"),
        "settings": wf_file.get("settings") or cur.get("settings", {}),
        "staticData": cur.get("staticData"),
    }
    status, res = call("PATCH", f"/rest/workflows/{WF_ID}", payload)
    print(f"PATCH workflow -> HTTP {status}")
    if status not in (200, 201):
        print("Respons:", json.dumps(res, ensure_ascii=False)[:600])
        return 1

    updated = unwrap(res)
    version_id = updated.get("versionId")
    print(f"versionId baru: {version_id}")

    # Verifikasi mode setelah patch
    for node in updated.get("nodes", []):
        if node.get("name") == "Picu Crawler":
            try:
                new_mode = json.loads(node["parameters"].get("jsonBody", "{}")).get("mode")
            except json.JSONDecodeError:
                new_mode = "?"
            print(f"Picu Crawler: mode setelah PATCH = {new_mode}")
            if new_mode != "headed":
                print("GAGAL: mode tidak berubah menjadi headed.")
                return 1

    if not was_active:
        print("Workflow sedang tidak aktif; tidak perlu aktivasi ulang.")
        return 0

    time.sleep(2)

    # --- Aktivasi ulang agar trigger memakai versi baru ---
    status, act_raw = call(
        "POST",
        f"/rest/workflows/{WF_ID}/activate",
        {
            "versionId": version_id,
            "name": updated.get("name"),
            "description": "Crawl mode headed + sortir Terbaru (REVISI 2)",
        },
    )
    act = unwrap(act_raw)
    print(f"activate -> HTTP {status}")
    if status == 200:
        print("OK: workflow aktif dengan mode headed.")
        print("  activeVersionId:", act.get("activeVersionId"))
        print("  triggerCount   :", act.get("triggerCount"))
        return 0

    print("Respons activate:", json.dumps(act, ensure_ascii=False)[:500])
    return 1


if __name__ == "__main__":
    sys.exit(main())
