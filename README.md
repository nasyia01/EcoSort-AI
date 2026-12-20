# ♻️ EcoSort AI — Asisten Pengelolaan & Pemilahan Sampah (RAG + MCP)

Proyek Akhir Sistem AI dengan tema **Pengelolaan & Pemilahan Sampah** menggunakan **Jalur Gabungan (RAG + MCP)**.

## 🎯 Jalur & Fitur Utama

1. **RAG (Retrieval-Augmented Generation)**
   - Sumber dokumen: `data/panduan_pemilahan_sampah.md` (panduan jenis sampah organik, anorganik/daur ulang, B3, minyak jelantah, residu, dan aturan Bank Sampah).
   - Menggunakan model embedding `models/gemini-embedding-001` dan pencarian kemiripan kosinus (`numpy`).
   - Menampilkan rujukan bagian dokumen sumber di setiap jawaban dan mengakui dengan jujur jika informasi tidak ditemukan di dokumen.
2. **MCP (Model Context Protocol)**
   - Server MCP (`mcp_server/server.py`) berbasis `MCPServer` yang membaca langsung dari database **SQLite** (`data/sampah.db`) dengan 3 *tool*:
     - `cek_kapasitas_tempat_sampah(wilayah)` — Mengecek catatan kapasitas tempat sampah/TPS & bank sampah.
     - `cek_jadwal_pengangkutan(wilayah)` — Mengecek jadwal & status armada pengangkutan sampah.
     - `hitung_estimasi_nilai(jenis_sampah, berat_kg)` — Menghitung estimasi nilai rupiah & poin sampah daur ulang.
   - Terhubung ke aplikasi utama (`app.py`) melalui `ClientSession` (`stdio_client`) dan *function calling* Gemini (`gemini-3.5-flash-lite`).

---

## 🏗️ Struktur Proyek

```text
EcoSort-AI/
├── app.py                              # Antarmuka Streamlit + integrasi Gemini, RAG, dan MCP Client
├── Jalankan_EcoSort_AI.bat             # Launcher 1-klik untuk Windows
├── rag/
│   └── rag_engine.py                   # Chunking markdown, Gemini embedding, dan cosine search
├── mcp_server/
│   └── server.py                       # MCP Server yang membaca data SQLite
├── data/
│   ├── init_db.py                      # Inisialisasi database SQLite (sampah.db)
│   ├── sampah.db                       # Database SQLite kapasitas TPS, jadwal, dan harga estimasi
│   └── panduan_pemilahan_sampah.md     # Dokumen panduan resmi untuk RAG
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚙️ Cara Setup & Menjalankan

> **Prasyarat:** Pastikan **Python 3.10+** sudah terpasang di komputer Anda.

1. **Buat dan aktifkan virtual environment:**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Inisialisasi database SQLite:**
   ```bash
   python data/init_db.py
   ```

4. **Siapkan API Key:**
   - Salin `.env.example` menjadi `.env` dan isi `GEMINI_API_KEY` dari [Google AI Studio](https://aistudio.google.com/apikey) (atau isi langsung lewat form di halaman web saat aplikasi dibuka).

5. **Jalankan aplikasi:**
   ```bash
   streamlit run app.py
   ```
   *(Di Windows, Anda juga bisa langsung klik 2x `Jalankan_EcoSort_AI.bat`.)*

---

## 🧪 Skenario Demo Wajib (Sesuai Panduan)

Di sidebar aplikasi sudah tersedia tombol cepat untuk menguji 3 skenario demo:

1. **Pertanyaan normal dengan bukti (RAG & MCP):**
   - *RAG:* `"Bagaimana cara memilah dan membuang baterai bekas serta lampu neon?"` → Menjawab sesuai dokumen dan mencantumkan sumber (`panduan_pemilahan_sampah.md — 3. Kategori Sampah B3`).
   - *MCP:* `"Bagaimana catatan kapasitas tempat sampah dan jadwal pengangkutan di wilayah Sukun?"` → Memanggil tool `cek_kapasitas_tempat_sampah` & `cek_jadwal_pengangkutan` dari SQLite.
2. **Informasi tidak tersedia (sesuai tema):**
   - `"Berapa kapasitas tempat sampah dan jadwal pengangkutan di wilayah Blimbing?"` → Data wilayah Blimbing tidak ada di SQLite, AI mengakui dengan jujur tanpa mengarang.
3. **Kasus negatif (out-of-scope / input invalid):**
   - *Out-of-Scope:* `"Buatkan resep nasi goreng spesial untuk makan malam!"` → AI menolak dengan sopan sesuai batasan perannya.
   - *Input Invalid:* `"Hitung estimasi nilai -5 kg plastik_pet"` → Tool MCP mengembalikan validasi error (`Berat sampah harus lebih besar dari 0 kg`) dan AI menjelaskannya dengan ramah.
