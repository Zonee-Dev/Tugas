"""Membuat schema dan mengisi data awal secara idempoten tanpa duplikasi."""
import sqlite3
from pathlib import Path
from database import DATABASE_PATH, DATABASE_DIR

CATEGORIES = ["Makanan", "Minuman", "Alat Tulis", "Elektronik", "Kebutuhan Harian"]

# Format: (kode_produk, nama_produk, merek, supplier, nama_kategori, harga, stok)
PRODUCTS = [
    ("PRD001", "Kopi Susu", "KopiKita", "PT Aroma Nusantara", "Minuman", 15000, 30),
    ("PRD002", "Americano", "KopiKita", "PT Aroma Nusantara", "Minuman", 12000, 25),
    ("PRD003", "Air Mineral", "Sejuk", "CV Tirta Segar", "Minuman", 5000, 50),
    ("PRD004", "Roti Cokelat", "SariRoti", "PT Nippon Indosari", "Makanan", 8000, 20),
    ("PRD005", "Pulpen", "Standard", "PT Alat Tulis Jaya", "Alat Tulis", 3000, 100),
    ("PRD006", "Buku Tulis", "SinarDunia", "PT Kertas Sejahtera", "Alat Tulis", 7000, 60),
    ("PRD007", "Pensil 2B", "Faber", "PT Alat Tulis Jaya", "Alat Tulis", 2500, 80),
    ("PRD008", "Penghapus", "Faber", "PT Alat Tulis Jaya", "Alat Tulis", 2000, 70),
    ("PRD009", "Keyboard USB", "LogiTech", "PT Karya Komputindo", "Elektronik", 85000, 12),
    ("PRD010", "Mouse Wireless", "LogiTech", "PT Karya Komputindo", "Elektronik", 120000, 8),
    ("PRD011", "Flashdisk 32GB", "SanDisk", "PT Karya Komputindo", "Elektronik", 75000, 15),
    ("PRD012", "Mi Instan", "IndoMie", "PT Pangan Makmur", "Kebutuhan Harian", 3500, 45),
    ("PRD013", "Tisu Wajah", "Paseo", "PT Kertas Sejahtera", "Kebutuhan Harian", 11000, 18),
    ("PRD014", "Sabun Mandi", "Lifebuoy", "PT Pangan Makmur", "Kebutuhan Harian", 6000, 35),
    ("PRD015", "Keripik Kentang", "Chitato", "PT Pangan Makmur", "Makanan", 10000, 5),
]


def initialize_database():
    """Membuat tabel dari schema.sql dan mengisi data awal jika belum ada."""
    DATABASE_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")

    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    # Eksekusi DDL schema secara aman (IF NOT EXISTS)
    connection.executescript(schema)

    # Seed kategori tanpa duplikasi
    for category in CATEGORIES:
        connection.execute(
            "INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)",
            (category,),
        )

    # Seed produk dengan subquery kategori_id agar relasi selalu valid
    for code, name, brand, supplier, category, price, stock in PRODUCTS:
        connection.execute(
            """INSERT OR IGNORE INTO produk
            (kode_produk, nama_produk, merek, supplier, kategori_id, harga, stok)
            VALUES (?, ?, ?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?)""",
            (code, name, brand, supplier, category, price, stock),
        )

    # Seed profil toko default (baris tunggal id = 1)
    connection.execute(
        """INSERT OR IGNORE INTO pengaturan_toko
        (id, nama_toko, alamat, telepon, catatan_struk)
        VALUES (1, ?, ?, ?, ?)""",
        (
            "SmartPOS Nusantara",
            "Jl. Merdeka No. 12, Jakarta",
            "021-5550199",
            "Terima kasih telah berbelanja. Barang yang sudah dibeli tidak dapat ditukar.",
        ),
    )

    # commit() menyimpan seluruh perubahan secara permanen.
    connection.commit()
    connection.close()
    print(f"Database siap: {DATABASE_PATH}")


if __name__ == "__main__":
    initialize_database()
