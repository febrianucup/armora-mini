import json
import re

from langchain_core.tools import tool

from app.clients.graph import get_graph_client

_TYPES = {
    "undang-undang": "UU", "uu": "UU",
    "peraturan pemerintah": "PP", "pp": "PP",
    "peraturan presiden": "Perpres", "perpres": "Perpres",
    "peraturan menteri": "Permen", "permen": "Permen",
}

_STOPWORDS = {
    "peraturan", "apa", "saja", "tentang", "yang", "mengenai",
    "dan", "atau", "di", "ke", "dari", "ada", "apakah", "bagaimana",
    "status", "dasar", "hukum", "dampak", "turunan", "terpengaruh",
    "masih", "berlaku", "dicabut", "diubah", "terkait", "soal",
    "menerbitkan", "diterbitkan", "mengeluarkan", "membuat",
    "kementerian", "kementrian",
}


def normalize(text: str) -> dict:
    lowered = text.lower()
    reg_type = next((v for k, v in _TYPES.items() if k in lowered), None)
    match = re.search(r"(\d+)\s*(?:/|tahun|th\.?|\s)\s*((?:19|20)\d{2})", lowered)
    number = match.group(1) if match else None
    year = match.group(2) if match else None
    if number:
        q = None
    else:
        cleaned = re.sub(r"[^\w\s]", " ", lowered)
        words = [w for w in cleaned.split() if w not in _STOPWORDS and len(w) > 1]
        q = " ".join(words) if words else None
    return {"reg_type": reg_type, "number": number, "year": year, "q": q}


@tool
def search_regulations(query: str) -> str:
    """Cari peraturan berdasarkan nomor (mis. 'UU 13/2003'), judul, atau topik.
    Pakai pertama saat user menyebut peraturan/topik untuk menemukan _key."""
    parsed = normalize(query)
    results = get_graph_client().search_regulations(**parsed, limit=5)
    return json.dumps(results, ensure_ascii=False)


@tool
def check_status(regulation_key: str) -> str:
    """Cek status peraturan (berlaku/diubah/dicabut) serta peraturan yang mengubah/mencabutnya.
    Pakai setelah _key peraturan diketahui."""
    return json.dumps(get_graph_client().check_status(regulation_key), ensure_ascii=False)


@tool
def search_legal_basis(regulation_key: str, max_depth: int = 2) -> str:
    """Telusuri peraturan yang menjadi dasar hukum, beberapa tingkat ke atas (1..3).
    Pakai untuk pertanyaan 'didasarkan pada', 'dasar hukum', 'berdasarkan'."""
    results = get_graph_client().search_legal_basis(regulation_key, max_depth=max_depth)
    return json.dumps(results, ensure_ascii=False)


@tool
def search_impact(regulation_key: str, max_depth: int = 2) -> str:
    """Telusuri peraturan turunan/terdampak, beberapa tingkat ke bawah (1..3).
    Pakai untuk pertanyaan 'dampak', 'turunan', 'terpengaruh'."""
    results = get_graph_client().search_impact(regulation_key, max_depth=max_depth)
    return json.dumps(results, ensure_ascii=False)

@tool
def search_article_content(q: str, limit: int = 5, doc_key: str = "") -> str:
    """Cari potongan isi teks pasal peraturan paling relevan dari Qdrant Vector DB,
    lengkap dengan status hukum dinamis (berlaku/diubah/dicabut)."""
    results = get_graph_client().search_article_content(q=q, limit=limit, doc_key=doc_key)
    return json.dumps(results, ensure_ascii=False)


@tool
def get_regulation_articles(regulation_key: str, article: str = "") -> str:
    """Ambil teks pasal milik peraturan tertentu berdasarkan _key peraturan
    dan opsional nomor pasal (mis. 'Pasal 1')."""
    results = get_graph_client().get_regulation_articles(key=regulation_key, article=article)
    return json.dumps(results, ensure_ascii=False)
