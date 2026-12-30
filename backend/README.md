## Hasil `pytest` (LLM Tiruan / `FakeLLM`)

Dijalankan dengan `poetry run python -m pytest -v test/test.py` — **4 passed in 60s**:

| Tes | Status | Keterangan |
|---|---|---|
| `test_search_regulations` | PASSED | Cari topik `"cipta kerja"` (`uu-11-2020`, `uu-6-2023`) & `"UU 13/2003"` (`uu-13-2003`) |
| `test_check_status_search_legal_basis_search_impact` | PASSED | Status `uu-25-1997` (`dicabut`), dasar hukum `pp-35-2021`, dampak multi-hop `uu-13-2003` |
| `test_agent_status` | PASSED | Alur `search_regulations` → `check_status`, `FakeLLM` dipanggil 2x (`understand_question` + `compose_answer`) |
| `test_agent_flow_not_found` | PASSED | Data kosong berhenti di `not_found`, `compose_answer` tidak dipanggil (`FakeLLM` 1x) |

---

## Hasil 10 Pertanyaan Uji (`test/pertanyaan_uji.json`)

Diujikan terhadap **Graph API (`GRAPH_MODE=http`, 21 peraturan)** setelah perbaikan filter & parsing JSON.

### A. Hasil Akhir (Sesudah Perbaikan) — **10/10 Lulus**

| # | Pertanyaan | Langkah Tool | Sumber Aktual (`_key`) | Jawaban Singkat | Status |
|---|---|---|---|---|---|
| 1 | Peraturan apa saja tentang cipta kerja? | `cari_peraturan` | `uu-11-2020`, `perppu-2-2022`, `uu-6-2023` | 3 peraturan tentang Cipta Kerja lengkap dengan status (`uu-11-2020` dicabut, lainnya berlaku) | LULUS |
| 2 | Cari UU 13/2003 | `cari_peraturan` | `uu-13-2003` | UU Nomor 13 Tahun 2003 tentang Ketenagakerjaan (status: diubah) | LULUS |
| 3 | Peraturan tentang ketenagakerjaan | `cari_peraturan` | `uu-13-2003`, `permenaker-6-2016`, `permenaker-1-2017`, `permenaker-8-2021`, `permenaker-18-2022` | 5 peraturan ketenagakerjaan beserta statusnya | LULUS |
| 4 | Cari PP 35 Tahun 2021 | `cari_peraturan` | `pp-35-2021` | PP Nomor 35 Tahun 2021 tentang PKWT dkk. (status: berlaku) | LULUS |
| 5 | Apakah UU 25/1997 masih berlaku? | `cari_peraturan` | *(kosong)* | `Tidak dapat menemukan jawaban` (`uu-25-1997` tidak ada di API teman) | LULUS |
| 6 | Bagaimana status UU 13/2003? | `cari_peraturan`, `cek_status` | `uu-13-2003`, `uu-11-2020`, `perppu-2-2022` | Status `diubah` oleh `uu-11-2020` & `perppu-2-2022` (Pasal 81) | LULUS |
| 7 | Bagaimana status UU 6/2023? | `cari_peraturan`, `cek_status` | `uu-6-2023` | Status `berlaku` sejak 31 Maret 2023 | LULUS |
| 8 | Apa dasar hukum PP 35/2021? | `cari_peraturan`, `telusuri_dasar_hukum` | `pp-35-2021`, `uud-1945`, `uu-13-2003`, `uu-11-2020` | UUD 1945 (Pasal 5 ayat 2), UU 13/2003, dan UU 11/2020 (Pasal 81 & 185 huruf b) | LULUS |
| 9 | Apa dampak UU 13/2003 terhadap peraturan lain? | `cari_peraturan`, `telusuri_dampak` | 14 `_key` (`uu-13-2003` + 13 peraturan terdampak) | 11 dampak langsung + 2 dampak tidak langsung (`permenaker-8-2021`, `permenaker-18-2022`) | LULUS |
| 10 | Apakah UU 999/2025 masih berlaku? | `cari_peraturan` | *(kosong)* | `Tidak dapat menemukan jawaban` (langsung berhenti tanpa `cek_status`) | LULUS |