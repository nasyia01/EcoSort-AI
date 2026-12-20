import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "sampah.db"


def init_db(db_path: Path = DB_PATH) -> None:
    """Membuat dan mengisi database SQLite untuk data kapasitas TPS, jadwal, dan estimasi nilai."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kapasitas_tempat_sampah (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama_lokasi TEXT NOT NULL,
            wilayah TEXT NOT NULL,
            jenis_wadah TEXT NOT NULL,
            kapasitas_persen INTEGER NOT NULL,
            status TEXT NOT NULL,
            terakhir_diperbarui TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS jadwal_pengangkutan (
            wilayah TEXT PRIMARY KEY,
            organik TEXT NOT NULL,
            anorganik TEXT NOT NULL,
            residu TEXT NOT NULL,
            status_armada TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS estimasi_nilai (
            jenis_sampah TEXT PRIMARY KEY,
            nama_tampilan TEXT NOT NULL,
            harga_rp INTEGER NOT NULL,
            poin INTEGER NOT NULL
        )
    """)

    # Isi data awal hanya jika tabel masih kosong
    if cur.execute("SELECT COUNT(*) FROM kapasitas_tempat_sampah").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO kapasitas_tempat_sampah
            (nama_lokasi, wilayah, jenis_wadah, kapasitas_persen, status, terakhir_diperbarui)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("TPS 3R Sukun Raya", "Sukun", "Organik & Anorganik", 85, "Hampir Penuh", "2026-12-20 07:30 WIB"),
                ("Bank Sampah BSM Induk", "Sukun", "Anorganik Daur Ulang", 45, "Aman", "2026-12-20 07:30 WIB"),
                ("TPS Lowokwaru Indah", "Lowokwaru", "Residu & Organik", 92, "Penuh - Perlu Angkut", "2026-12-20 07:45 WIB"),
                ("Bank Sampah Hijau Lestari", "Lowokwaru", "Plastik & Kertas", 30, "Aman", "2026-12-20 07:45 WIB"),
                ("TPS Klojen Tengah", "Klojen", "Campuran Terpilah", 60, "Aman", "2026-12-20 07:15 WIB"),
                ("TPS 3R Mulyoagung", "Dau", "Organik & Kompos", 70, "Normal", "2026-12-20 07:00 WIB"),
            ],
        )

    if cur.execute("SELECT COUNT(*) FROM jadwal_pengangkutan").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO jadwal_pengangkutan
            (wilayah, organik, anorganik, residu, status_armada)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("lowokwaru", "Senin, Rabu, Jumat (06.00 - 09.00 WIB)", "Selasa & Sabtu (07.00 - 10.00 WIB)", "Kamis (06.00 - 09.00 WIB)", "Beroperasi Normal"),
                ("sukun", "Senin, Kamis (06.00 - 09.00 WIB)", "Rabu & Sabtu (07.00 - 10.00 WIB)", "Jumat (06.00 - 09.00 WIB)", "Beroperasi Normal"),
                ("klojen", "Setiap hari (05.30 - 08.00 WIB)", "Selasa & Jumat (08.00 - 11.00 WIB)", "Minggu (06.00 - 09.00 WIB)", "Beroperasi Normal"),
            ],
        )

    if cur.execute("SELECT COUNT(*) FROM estimasi_nilai").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO estimasi_nilai (jenis_sampah, nama_tampilan, harga_rp, poin)
            VALUES (?, ?, ?, ?)
            """,
            [
                ("plastik_pet", "Botol Plastik PET Bersih", 3500, 35),
                ("kardus", "Kardus Kering", 2200, 22),
                ("kertas", "Kertas HVS / Koran", 2500, 25),
                ("kaleng", "Kaleng Aluminium", 14000, 140),
                ("kaca", "Botol Kaca Utuh", 1000, 10),
                ("jelantah", "Minyak Jelantah", 6000, 60),
            ],
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database SQLite berhasil dibuat di: {DB_PATH}")
