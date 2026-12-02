"""Pengujian otomatis 14 skenario wajib SmartPOS (Bagian F TUGAS_MAHASISWA.txt)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook

import app as smartpos_app
import database
import init_db


class SmartPOSTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmpdir.name)
        self.db_path = tmp_path / "test_smartpos.db"
        self.export_dir = tmp_path / "exports"
        self.backup_dir = tmp_path / "backups"
        self.export_dir.mkdir()
        self.backup_dir.mkdir()

        database.DATABASE_DIR = tmp_path
        database.DATABASE_PATH = self.db_path
        init_db.DATABASE_DIR = tmp_path
        init_db.DATABASE_PATH = self.db_path
        smartpos_app.EXPORT_DIR = self.export_dir
        smartpos_app.BACKUP_DIR = self.backup_dir

        init_db.initialize_database()
        smartpos_app.app.config["TESTING"] = True
        self.client = smartpos_app.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_01_02_init_and_idempotent_seed(self):
        """F.1 & F.2: Database dapat dibuat dari awal dan seed berulang tidak menduplikasi data."""
        init_db.initialize_database()
        conn = database.get_db_connection()
        cat_count = conn.execute("SELECT COUNT(*) FROM kategori").fetchone()[0]
        prod_count = conn.execute("SELECT COUNT(*) FROM produk").fetchone()[0]
        conn.close()
        self.assertEqual(cat_count, len(init_db.CATEGORIES))
        self.assertEqual(prod_count, len(init_db.PRODUCTS))

    def test_03_04_05_product_crud_duplicate_and_filters(self):
        """F.3, F.4, F.5: CRUD produk, penolakan kode duplikat, pencarian dan filter rentang harga."""
        res = self.client.post(
            "/produk/tambah",
            data={
                "kode_produk": "PRD900",
                "nama_produk": "Teh Hijau",
                "merek": "Segar",
                "supplier": "PT Teh Nusantara",
                "kategori_id": "2",
                "harga": "9000",
                "stok": "15",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Produk berhasil ditambahkan", res.data)

        # Kode duplikat ditolak
        dup = self.client.post(
            "/produk/tambah",
            data={
                "kode_produk": "PRD900",
                "nama_produk": "Teh Duplikat",
                "merek": "Segar",
                "supplier": "PT Lain",
                "kategori_id": "2",
                "harga": "9500",
                "stok": "10",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Kode produk sudah terdaftar", dup.data)

        # Pencarian & filter rentang harga (D.1)
        filtered = self.client.get("/produk?q=Teh&harga_min=8000&harga_max=10000")
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b"PRD900", filtered.data)

        # Edit produk
        conn = database.get_db_connection()
        pid = conn.execute("SELECT id FROM produk WHERE kode_produk = 'PRD900'").fetchone()["id"]
        conn.close()
        edited = self.client.post(
            f"/produk/edit/{pid}",
            data={
                "nama_produk": "Teh Hijau Premium",
                "merek": "SegarPlus",
                "supplier": "PT Teh Nusantara",
                "kategori_id": "2",
                "harga": "11000",
                "stok": "20",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Produk berhasil diubah", edited.data)
        self.assertIn(b"Teh Hijau Premium", edited.data)

        # Hapus produk
        deleted = self.client.post(f"/produk/hapus/{pid}", follow_redirects=True)
        self.assertIn(b"Produk berhasil dihapus", deleted.data)

    def test_06_07_08_09_10_11_checkout_rollback_snapshot_and_cancel(self):
        """F.6-F.11 + D.4 + D.7: Checkout multi-produk, stok berkurang, penolakan stok/bayar kurang, rollback, snapshot, dan pembatalan."""
        conn = database.get_db_connection()
        p1 = conn.execute("SELECT id, stok, harga, nama_produk FROM produk WHERE kode_produk = 'PRD001'").fetchone()
        p2 = conn.execute("SELECT id, stok, harga, nama_produk FROM produk WHERE kode_produk = 'PRD004'").fetchone()
        conn.close()

        # F.8: Stok tidak mencukupi ditolak
        over_stock = self.client.post(
            "/kasir/checkout",
            data={"items": f"{p1['id']}:{p1['stok'] + 5}", "diskon": "0", "jumlah_bayar": "9999999"},
            follow_redirects=True,
        )
        self.assertIn(b"tidak mencukupi", over_stock.data)

        # F.9: Pembayaran kurang ditolak
        under_pay = self.client.post(
            "/kasir/checkout",
            data={"items": f"{p1['id']}:1", "diskon": "0", "jumlah_bayar": "1000"},
            follow_redirects=True,
        )
        self.assertIn(b"Uang pembayaran kurang", under_pay.data)

        # F.10: Rollback menjaga stok tetap utuh setelah gagal
        conn = database.get_db_connection()
        stok_after_fail = conn.execute("SELECT stok FROM produk WHERE id = ?", (p1["id"],)).fetchone()["stok"]
        conn.close()
        self.assertEqual(stok_after_fail, p1["stok"])

        # Diskon melebihi subtotal ditolak (D.4)
        bad_disc = self.client.post(
            "/kasir/checkout",
            data={"items": f"{p1['id']}:1", "diskon": "50000", "jumlah_bayar": "50000"},
            follow_redirects=True,
        )
        self.assertIn(b"Diskon tidak boleh melebihi subtotal", bad_disc.data)

        # F.6 & F.7: Transaksi multi-produk dengan diskon valid berhasil dan stok berkurang
        subtotal = p1["harga"] * 2 + p2["harga"] * 1
        diskon = 3000
        total = subtotal - diskon
        ok = self.client.post(
            "/kasir/checkout",
            data={"items": f"{p1['id']}:2,{p2['id']}:1", "diskon": str(diskon), "jumlah_bayar": str(total + 2000)},
            follow_redirects=True,
        )
        self.assertEqual(ok.status_code, 200)
        self.assertIn(b"Transaksi berhasil disimpan", ok.data)

        conn = database.get_db_connection()
        new_s1 = conn.execute("SELECT stok FROM produk WHERE id = ?", (p1["id"],)).fetchone()["stok"]
        new_s2 = conn.execute("SELECT stok FROM produk WHERE id = ?", (p2["id"],)).fetchone()["stok"]
        trx = conn.execute("SELECT * FROM transaksi ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        self.assertEqual(new_s1, p1["stok"] - 2)
        self.assertEqual(new_s2, p2["stok"] - 1)

        # F.11: Snapshot nama & harga pada detail_transaksi tidak berubah saat master produk diubah
        self.client.post(
            f"/produk/edit/{p1['id']}",
            data={
                "nama_produk": "Kopi Susu Ganti Nama",
                "merek": "KopiKita",
                "supplier": "PT Aroma Nusantara",
                "kategori_id": "2",
                "harga": "99000",
                "stok": str(new_s1),
            },
            follow_redirects=True,
        )
        detail_res = self.client.get(f"/transaksi/{trx['id']}")
        self.assertIn(b"Kopi Susu", detail_res.data)
        self.assertNotIn(b"Kopi Susu Ganti Nama", detail_res.data)

        # D.7: Pembatalan transaksi mengembalikan stok
        cancel_res = self.client.post(f"/transaksi/{trx['id']}/batal", follow_redirects=True)
        self.assertIn(b"Transaksi berhasil dibatalkan", cancel_res.data)
        conn = database.get_db_connection()
        restored_s1 = conn.execute("SELECT stok FROM produk WHERE id = ?", (p1["id"],)).fetchone()["stok"]
        conn.close()
        self.assertEqual(restored_s1, p1["stok"])

    def test_12_13_14_excel_backup_and_all_routes(self):
        """F.12, F.13, F.14 + D.5 + D.9: Export Excel 3 sheet, Backup SQLite, Pengaturan Toko, dan semua menu HTTP 200."""
        # Buat satu transaksi selesai agar Excel terisi data
        conn = database.get_db_connection()
        p1 = conn.execute("SELECT id, harga FROM produk WHERE kode_produk = 'PRD001'").fetchone()
        conn.close()
        self.client.post(
            "/kasir/checkout",
            data={"items": f"{p1['id']}:2", "diskon": "0", "jumlah_bayar": str(p1["harga"] * 2)},
            follow_redirects=True,
        )

        # F.12: Export Excel dapat dibuka dan punya 3 worksheet
        exp = self.client.get("/transaksi/export")
        self.assertEqual(exp.status_code, 200)
        xlsx_files = list(self.export_dir.glob("*.xlsx"))
        self.assertEqual(len(xlsx_files), 1)
        wb = load_workbook(xlsx_files[0])
        self.assertEqual(wb.sheetnames, ["Ringkasan Transaksi", "Detail Penjualan", "Rekap Per Produk"])

        # F.13: Backup database dapat dibuat dan diunduh
        bkp = self.client.post("/backup/create", follow_redirects=True)
        self.assertEqual(bkp.status_code, 200)
        db_files = list(self.backup_dir.glob("*.db"))
        self.assertEqual(len(db_files), 1)
        dl = self.client.get(f"/backup/download/{db_files[0].name}")
        self.assertEqual(dl.status_code, 200)

        # D.9: Pengaturan Toko
        set_res = self.client.post(
            "/pengaturan",
            data={
                "nama_toko": "Toko Berkah Jaya",
                "alamat": "Jl. Sudirman No. 8",
                "telepon": "021-998877",
                "catatan_struk": "Terima kasih!",
            },
            follow_redirects=True,
        )
        self.assertEqual(set_res.status_code, 200)
        self.assertIn(b"Toko Berkah Jaya", set_res.data)

        # D.8: Mutasi stok masuk & keluar
        stok_res = self.client.post(
            "/stok/tambah",
            data={
                "produk_id": str(p1["id"]),
                "jenis": "MASUK",
                "jumlah": "5",
                "keterangan": "Restok supplier",
            },
            follow_redirects=True,
        )
        self.assertEqual(stok_res.status_code, 200)
        self.assertIn(b"Restok supplier", stok_res.data)

        # F.14: Semua menu utama dapat diakses tanpa error
        for route in ["/", "/kasir", "/produk", "/produk/tambah", "/stok", "/kategori", "/transaksi", "/pengaturan", "/backup"]:
            page = self.client.get(route)
            self.assertEqual(page.status_code, 200, f"Route {route} gagal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
