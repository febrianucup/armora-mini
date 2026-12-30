import json
import logging
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class GraphClient(Protocol):
    def search_regulations(self, q=None, reg_type=None, number=None, year=None, limit=5) -> list[dict]: ...
    def check_status(self, key: str) -> dict: ...
    def search_legal_basis(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]: ...
    def search_impact(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]: ...
    def search_article_content(self, q: str, limit: int = 5, doc_key: str = "") -> list[dict]: ...
    def get_regulation_articles(self, key: str, article: str = "") -> list[dict]: ...

class MockGraphClient:
    def __init__(self, path: Path | None = None) -> None:
        file_path = path or Path(__file__).resolve().parent.parent / "mocks" / "peraturan.json"
        self.data = json.loads(file_path.read_text(encoding="utf-8"))

    def _find(self, key: str) -> dict | None:
        return next((item for item in self.data["peraturan"] if item["_key"] == key), None)

    def search_regulations(self, q=None, reg_type=None, number=None, year=None, limit=5) -> list[dict]:
        results = []
        for item in self.data["peraturan"]:
            if reg_type and item.get("jenis", "").lower() != reg_type.lower():
                continue
            if number and str(item.get("nomor")) != str(number):
                continue
            if year and str(item.get("tahun")) != str(year):
                continue
            text = " ".join([item.get("judul", ""), " ".join(item.get("topik", []))]).lower()
            if q and not all(word in text for word in q.lower().split()):
                continue
            results.append(item)
        return results[:limit]

    def check_status(self, key: str) -> dict:
        item = self._find(key)
        if not item:
            return {}

        def edge(name: str) -> list[dict]:
            return [
                {
                    "_key": e["to"],
                    "judul": (self._find(e["to"]) or {}).get("judul", ""),
                    "url_sumber": (self._find(e["to"]) or {}).get("url_sumber"),
                }
                for e in self.data.get(name, []) if e["from"] == key
            ]

        return {
            "_key": item["_key"],
            "judul": item["judul"],
            "status": item.get("status"),
            "dicabut_oleh": edge("dicabut_oleh"),
            "diubah_oleh": edge("diubah_oleh"),
            "url_sumber": item.get("url_sumber"),
        }

    def _traverse(self, key: str, edge_name: str, max_depth: int, limit: int) -> list[dict]:
        results, frontier, seen = [], [(key, 0)], {key}
        while frontier:
            current, depth = frontier.pop(0)
            if depth >= max_depth:
                continue
            for e in self.data.get(edge_name, []):
                if e["from"] != current or e["to"] in seen:
                    continue
                target = self._find(e["to"])
                if target:
                    results.append({
                        "_key": target["_key"],
                        "judul": target["judul"],
                        "relasi": edge_name,
                        "dari": current,
                        "url_sumber": target.get("url_sumber"),
                    })
                    seen.add(e["to"])
                    frontier.append((e["to"], depth + 1))
        return results[:limit]

    def search_legal_basis(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        return self._traverse(key, "dasar_hukum", max_depth, limit)

    def search_impact(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        return self._traverse(key, "dampak", max_depth, limit)

    def search_article_content(self, q: str, limit: int = 5, doc_key: str = "") -> list[dict]:
        return []

    def get_regulation_articles(self, key: str, article: str = "") -> list[dict]:
        return []


class HttpGraphClient:
    def __init__(self) -> None:
        headers = {}
        if settings.graph_api_token:
            headers["Authorization"] = f"Bearer {settings.graph_api_token}"
        self._client = httpx.Client(
            base_url=settings.graph_api_base_url.rstrip("/"),
            headers=headers,
            timeout=settings.graph_api_timeout_seconds,
        )

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            response = self._client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise GraphClientError("TIMEOUT", f"Graph API timeout: {exc}") from exc
        except httpx.HTTPError as exc:
            raise GraphClientError("unreachable", f"Graph API unreachable: {exc}") from exc
        if response.status_code >= 400:
            raise GraphClientError(f"http_{response.status_code}", response.text[:200], response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise GraphClientError("invalid_json", str(exc)) from exc

    @staticmethod
    def _unwrap_list(data: Any, *keys: str) -> list[dict]:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for k in (*keys, "data", "items", "nodes", "hasil"):
                val = data.get(k)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
        return []
    
    def _url_map(self) -> dict[str, str]:
        data = self._get("/peraturan", {
            "limit": 100
        })
        return {
            p["_key"]: p["url_sumber"]
            for p in self._unwrap_list(data, "peraturan")
            if p.get("_key") and p.get("url_sumber")
        }
    
    def _fill_urls(self, items: list[dict]) -> list[dict]:
        if not any(not item.get("url_sumber") for item in items):
            return items
        mapping = self._url_map()
        for item in items:
            if not item.get("url_sumber"):
                lookup_key = item.get("_key") or item.get("doc_key")
                item["url_sumber"] = mapping.get(lookup_key)
        return items

    def search_regulations(self, q=None, reg_type=None, number=None, year=None, limit=5) -> list[dict]:
        params = {
            k: v
            for k, v in {"q": q, "jenis": reg_type, "nomor": number, "tahun": year, "limit": limit}.items()
            if v
        }
        data = self._get("/peraturan", params)
        items = self._unwrap_list(data, "peraturan")
        if reg_type:
            items = [item for item in items if str(item.get("jenis", "")).lower() == reg_type.lower()]
        if number:
            items = [item for item in items if str(item.get("nomor", "")) == str(number)]
        if year:
            items = [item for item in items if str(item.get("tahun", "")) == str(year)]
        return items[:limit]

    def check_status(self, key: str) -> dict:
        data = self._get(f"/peraturan/{key}/status") or {}
        if isinstance(data, dict):
            for field in ("dicabut_oleh", "diubah_oleh"):
                if isinstance(data.get(field), list):
                    self._fill_urls(data[field])
        return data

    def search_legal_basis(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        data = self._get(f"/peraturan/{key}/dasar-hukum", {"depth": max_depth, "limit": limit})
        return self._fill_urls(self._unwrap_list(data, "dasar_hukum", "peraturan"))

    def search_impact(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        data = self._get(f"/peraturan/{key}/dampak", {"depth": max_depth, "limit": limit})
        return self._fill_urls(self._unwrap_list(data, "dampak", "terdampak"))

    def search_article_content(self, q: str, limit: int = 5, doc_key: str = "") -> list[dict]:
        params: dict[str, Any] = {
            "q": q,
            "limit": limit,
        }
        if doc_key:
            params["doc_key"] = doc_key
        data = self._get("/chunks/search", params=params)
        return self._fill_urls(self._unwrap_list(data, "chunks", "results"))

    def get_regulation_articles(self, key: str, article: str = "") -> list[dict]:
        params = {"pasal": article} if article else None
        data = self._get(f"/peraturan/{key}/chunks", params=params)
        return self._fill_urls(self._unwrap_list(data, "chunks", "results"))

class ArangoGraphClient:
    _EDGE_QUERIES = {
        "dasar_hukum": """
            FOR v, e IN 1..@max_depth OUTBOUND @start_id dasar_hukum
              OPTIONS { uniqueVertices: "global", order: "bfs" }
              LIMIT @limit
              RETURN {
                _key: v._key,
                judul: v.judul,
                relasi: "dasar_hukum",
                dari: PARSE_IDENTIFIER(e._from).key,
                url_sumber: v.url_sumber
              }
        """,
        "dampak": """
            FOR v, e IN 1..@max_depth OUTBOUND @start_id dampak
              OPTIONS { uniqueVertices: "global", order: "bfs" }
              LIMIT @limit
              RETURN {
                _key: v._key,
                judul: v.judul,
                relasi: "dampak",
                dari: PARSE_IDENTIFIER(e._from).key,
                url_sumber: v.url_sumber
              }
        """,
    }

    def __init__(self) -> None:
        self._db = settings.arango_db
        self._client = httpx.Client(
            base_url=settings.arango_url.rstrip("/"),
            auth=(settings.arango_username, settings.arango_password),
            timeout=settings.arango_timeout_seconds,
        )

    def _query(self, aql: str, bind_vars: dict[str, Any]) -> list[Any]:
        try:
            response = self._client.post(
                f"/_db/{self._db}/_api/cursor",
                json={"query": aql, "bindVars": bind_vars},
            )
        except httpx.TimeoutException as exc:
            raise GraphClientError("TIMEOUT", f"ArangoDB timeout: {exc}") from exc
        except httpx.HTTPError as exc:
            raise GraphClientError("unreachable", f"ArangoDB unreachable: {exc}") from exc
        if response.status_code >= 400:
            raise GraphClientError(f"http_{response.status_code}", response.text[:200], response.status_code)
        try:
            body = response.json()
        except ValueError as exc:
            raise GraphClientError("invalid_json", str(exc)) from exc
        return list(body.get("result", []))

    def search_regulations(self, q=None, reg_type=None, number=None, year=None, limit=5) -> list[dict]:
        keywords = q.lower().split() if q else []
        aql = """
            FOR p IN peraturan
              LET text = LOWER(CONCAT_SEPARATOR(" ", p.judul, CONCAT_SEPARATOR(" ", p.topik)))
              FILTER @reg_type == null OR LOWER(p.jenis) == LOWER(@reg_type)
              FILTER @number == null OR TO_STRING(p.nomor) == TO_STRING(@number)
              FILTER @year == null OR TO_STRING(p.tahun) == TO_STRING(@year)
              FILTER LENGTH(@keywords) == 0 OR LENGTH(
                FOR k IN @keywords FILTER CONTAINS(text, k) RETURN 1
              ) == LENGTH(@keywords)
              LIMIT @limit
              RETURN UNSET(p, "_id", "_rev")
        """
        return self._query(
            aql,
            bind_vars={
                "reg_type": reg_type,
                "number": str(number) if number is not None else None,
                "year": str(year) if year is not None else None,
                "keywords": keywords,
                "limit": int(limit),
            },
        )

    def check_status(self, key: str) -> dict:
        aql = """
            LET p = DOCUMENT(CONCAT("peraturan/", @key))
            FILTER p != null
            LET revoked = (
              FOR v IN 1..1 OUTBOUND p dicabut_oleh
                RETURN { _key: v._key, judul: v.judul, url_sumber: v.url_sumber }
            )
            LET amended = (
              FOR v IN 1..1 OUTBOUND p diubah_oleh
                RETURN { _key: v._key, judul: v.judul, url_sumber: v.url_sumber }
            )
            RETURN {
              _key: p._key,
              judul: p.judul,
              status: p.status,
              dicabut_oleh: revoked,
              diubah_oleh: amended,
              url_sumber: p.url_sumber
            }
        """
        results = self._query(aql, bind_vars={"key": key})
        return results[0] if results else {}

    def _search_edge(self, key: str, edge_name: str, max_depth: int, limit: int) -> list[dict]:
        aql = self._EDGE_QUERIES[edge_name]
        depth = max(1, min(int(max_depth), 3))
        return self._query(
            aql,
            bind_vars={
                "start_id": f"peraturan/{key}",
                "max_depth": depth,
                "limit": int(limit),
            },
        )

    def search_legal_basis(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        return self._search_edge(key, "dasar_hukum", max_depth, limit)

    def search_impact(self, key: str, max_depth: int = 2, limit: int = 20) -> list[dict]:
        return self._search_edge(key, "dampak", max_depth, limit)

    def search_article_content(self, q: str, limit: int = 5, doc_key: str = "") -> list[dict]:
        return []

    def get_regulation_articles(self, key: str, article: str = "") -> list[dict]:
        return []


_client: GraphClient | None = None


def get_graph_client() -> GraphClient:
    global _client
    if _client is None:
        if settings.graph_mode == "http":
            _client = HttpGraphClient()
        elif settings.graph_mode == "arango":
            _client = ArangoGraphClient()
        else:
            _client = MockGraphClient()
    return _client


class GraphClientError(RuntimeError):
    """Error from graph API so callers can distinguish failure types."""

    def __init__(self, code: str, message: str, status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
