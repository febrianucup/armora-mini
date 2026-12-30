import json
import os
from pathlib import Path

import httpx

ARANGO_URL = os.getenv("ARANGO_URL", "http://127.0.0.1:8529").rstrip("/")
ARANGO_DB = os.getenv("ARANGO_DB", "jdih")
ROOT_USER = os.getenv("ARANGO_ROOT_USER", "root")
ROOT_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD", "")
READONLY_USER = os.getenv("ARANGO_USERNAME", "jdih_reader")
READONLY_PASSWORD = os.getenv("ARANGO_READONLY_PASSWORD", "")

DATA_PATH = Path(__file__).resolve().parent.parent / "app" / "mocks" / "peraturan.json"
EDGE_COLLECTIONS = ("dasar_hukum", "dicabut_oleh", "diubah_oleh", "dampak")


def _ensure_collection(client: httpx.Client, name: str, is_edge: bool = False) -> None:
    if client.get(f"/_db/{ARANGO_DB}/_api/collection/{name}").status_code == 200:
        return
    r = client.post(
        f"/_db/{ARANGO_DB}/_api/collection",
        json={"name": name, "type": 3 if is_edge else 2},
    )
    r.raise_for_status()
    print(f"[ok] Collection '{name}' dibuat.")


def _upsert(client: httpx.Client, collection: str, docs: list[dict]) -> None:
    r = client.post(
        f"/_db/{ARANGO_DB}/_api/document/{collection}",
        params={"overwriteMode": "replace"},
        json=docs,
    )
    r.raise_for_status()
    print(f"[ok] {len(docs)} data masuk ke '{collection}'.")


def seed() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    with httpx.Client(base_url=ARANGO_URL, auth=(ROOT_USER, ROOT_PASSWORD), timeout=15.0) as client:
        _ensure_collection(client, "peraturan", is_edge=False)
        for edge_col in EDGE_COLLECTIONS:
            _ensure_collection(client, edge_col, is_edge=True)

        _upsert(client, "peraturan", data["peraturan"])
        for edge_col in EDGE_COLLECTIONS:
            edges = [
                {
                    "_key": f"{e['from']}__{e['to']}",
                    "_from": f"peraturan/{e['from']}",
                    "_to": f"peraturan/{e['to']}",
                }
                for e in data.get(edge_col, [])
            ]
            _upsert(client, edge_col, edges)

        # Pastikan izin jdih_reader hanya baca ("ro") di database dan semua collection
        client.put(f"/_api/user/{READONLY_USER}/database/{ARANGO_DB}", json={"grant": "ro"}).raise_for_status()
        for col in ("peraturan", *EDGE_COLLECTIONS):
            client.put(
                f"/_api/user/{READONLY_USER}/database/{ARANGO_DB}/{col}",
                json={"grant": "ro"},
            ).raise_for_status()
        print(f"[ok] Izin read-only ('ro') diterapkan untuk '{READONLY_USER}'.")

    # Verifikasi baca berhasil & tulis ditolak
    with httpx.Client(base_url=ARANGO_URL, auth=(READONLY_USER, READONLY_PASSWORD), timeout=15.0) as ro:
        check = ro.post(
            f"/_db/{ARANGO_DB}/_api/cursor",
            json={"query": "FOR p IN peraturan RETURN p._key", "bindVars": {}},
        )
        check.raise_for_status()
        print("[ok] Verifikasi baca:", check.json()["result"])

        write_try = ro.post(
            f"/_db/{ARANGO_DB}/_api/document/peraturan",
            json={"_key": "uji-tolak-tulis", "judul": "seharusnya ditolak"},
        )
        print(f"[ok] Uji tulis ditolak dengan status {write_try.status_code}")


if __name__ == "__main__":
    seed()
