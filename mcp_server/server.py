import json
import sqlite3
import sys
from pathlib import Path
from mcp.server.mcpserver import MCPServer

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data.init_db import DB_PATH, init_db

mcp = MCPServer("EcoSort-MCP-Server")


def _get_connection() -> sqlite3.Connection:
    """Membuka koneksi SQLite ke data/sampah.db (membuat otomatis jika belum ada)."""
    if not DB_PATH.exists():
        init_db(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@mcp.tool()
def cek_kapasitas_tempat_sampah(wilayah: str) -> str:
    """Mengecek catatan kapasitas tempat sampah/TPS dan bank sampah berdasarkan wilayah.

    Args:
        wilayah: Nama kecamatan/wilayah (contoh: Sukun, Lowokwaru, Klojen, Dau).
    """
    if not wilayah or not wilayah.strip():
        return json.dumps({
            "status": "error",
            "pesan": "Nama wilayah tidak boleh kosong."
        }, ensure_ascii=False)

    keyword = f"%{wilayah.strip().lower()}%"
    with _get_connection() as conn:
        rows = conn.execute(
            """
            SELECT nama_lokasi, wilayah, jenis_wadah, kapasitas_persen, status, terakhir_diperbarui
            FROM kapasitas_tempat_sampah
            WHERE LOWER(wilayah) LIKE ? OR LOWER(nama_lokasi) LIKE ?
            """,
            (keyword, keyword),
        ).fetchall()

        if not rows:
            tersedia = [
                r["wilayah"]
                for r in conn.execute("SELECT DISTINCT wilayah FROM kapasitas_tempat_sampah").fetchall()
            ]
            return json.dumps({
                "status": "not_found",
                "pesan": f"Catatan kapasitas tempat sampah untuk wilayah '{wilayah}' tidak ditemukan.",
                "wilayah_tersedia": tersedia,
            }, ensure_ascii=False)

        hasil = [dict(r) for r in rows]

    return json.dumps({"status": "ok", "hasil": hasil}, ensure_ascii=False)


@mcp.tool()
def cek_jadwal_pengangkutan(wilayah: str) -> str:
    """Mengecek jadwal dan status armada pengangkutan sampah organik, anorganik, dan residu.

    Args:
        wilayah: Nama wilayah/kecamatan (contoh: Lowokwaru, Sukun, Klojen).
    """
    if not wilayah or not wilayah.strip():
        return json.dumps({
            "status": "error",
            "pesan": "Nama wilayah tidak boleh kosong."
        }, ensure_ascii=False)

    key = wilayah.strip().lower()
    with _get_connection() as conn:
        row = conn.execute(
            """
            SELECT wilayah, organik, anorganik, residu, status_armada
            FROM jadwal_pengangkutan
            WHERE LOWER(wilayah) = ?
            """,
            (key,),
        ).fetchone()

        if not row:
            tersedia = [
                r["wilayah"]
                for r in conn.execute("SELECT wilayah FROM jadwal_pengangkutan").fetchall()
            ]
            return json.dumps({
                "status": "not_found",
                "pesan": f"Jadwal pengangkutan untuk wilayah '{wilayah}' belum tersedia di database.",
                "wilayah_tersedia": tersedia,
            }, ensure_ascii=False)

    return json.dumps({
        "status": "ok",
        "wilayah": row["wilayah"].title(),
        "jadwal": {
            "organik": row["organik"],
            "anorganik": row["anorganik"],
            "residu": row["residu"],
            "status_armada": row["status_armada"],
        },
    }, ensure_ascii=False)


@mcp.tool()
def hitung_estimasi_nilai(jenis_sampah: str, berat_kg: float) -> str:
    """Menghitung estimasi nilai rupiah dan poin dari sampah daur ulang yang disetor.

    Args:
        jenis_sampah: Jenis sampah (plastik_pet, kardus, kertas, kaleng, kaca, jelantah).
        berat_kg: Berat sampah dalam kilogram (harus lebih dari 0).
    """
    if berat_kg <= 0:
        return json.dumps({
            "status": "error",
            "pesan": "Berat sampah harus lebih besar dari 0 kg."
        }, ensure_ascii=False)

    key = jenis_sampah.strip().lower().replace(" ", "_")
    with _get_connection() as conn:
        row = conn.execute(
            "SELECT nama_tampilan, harga_rp, poin FROM estimasi_nilai WHERE jenis_sampah = ?",
            (key,),
        ).fetchone()

        if not row:
            tersedia = [
                r["jenis_sampah"]
                for r in conn.execute("SELECT jenis_sampah FROM estimasi_nilai").fetchall()
            ]
            return json.dumps({
                "status": "not_found",
                "pesan": f"Jenis sampah '{jenis_sampah}' tidak ditemukan di daftar harga.",
                "jenis_tersedia": tersedia,
            }, ensure_ascii=False)

    return json.dumps({
        "status": "ok",
        "jenis": row["nama_tampilan"],
        "berat_kg": berat_kg,
        "estimasi_rupiah": round(row["harga_rp"] * berat_kg),
        "estimasi_poin": round(row["poin"] * berat_kg),
    }, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
