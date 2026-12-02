# SmartPOS Nusantara (Flask + SQLite3)

Aplikasi Point of Sale (POS) dan manajemen inventaris lokal berbahasa Indonesia untuk mata kuliah **Automation System**. Dibangun menggunakan **Python**, **Flask**, **SQLite3** (tanpa ORM), **OpenPyXL**, **Tailwind CSS**, dan **JavaScript Vanilla** dengan tata letak *Top-Dock Command Bar* yang responsif.

- **Nama Aplikasi:** SmartPOS Nusantara
- **Anggota Kelompok:** `[Isi Nama Lengkap dan NIM Anggota]`

---

## Fitur yang Ditambahkan (Pengembangan)

Aplikasi ini mengembangkan project awal dengan penambahan fitur berikut:

1. **Filter Rentang Harga Produk (D.1):** Halaman `/produk` mendukung filter `harga_min` dan `harga_max` dengan validasi backend (`harga_min <= harga_max`).
2. **Lima Produk Terlaris (D.2):** Dashboard menampilkan 5 produk terlaris berdasarkan total unit terjual menggunakan `SUM()`, `INNER JOIN`, `GROUP BY`, `ORDER BY`, dan `LIMIT 5` (hanya menghitung transaksi berstatus `SELESAI`).
3. **Grafik Pendapatan 7 Hari Terakhir (D.3):** Dashboard menampilkan ringkasan pendapatan harian menggunakan `GROUP BY date(tanggal_transaksi)` yang di-reindex ke 7 hari kalender penuh sehingga hari tanpa transaksi tampil sebagai batang nol.
4. **Diskon Transaksi dengan Validasi Backend (D.4):** Kasir mendukung input diskon nominal Rupiah dengan validasi `0 <= diskon <= subtotal_kotor` dan `jumlah_bayar >= total_harga`.
5. **Worksheet Rekap Penjualan Per Produk pada Excel (D.5):** Export Excel menghasilkan 3 sheet: `Ringkasan Transaksi`, `Detail Penjualan`, dan `Rekap Per Produk`.
6. **Field Merek dan Supplier pada Produk (D.6):** Tabel `produk` menambahkan kolom `merek` dan `supplier`, lengkap dengan pencarian `LIKE` dan tampilan di katalog.
7. **Pembatalan Transaksi Aman (D.7):** Route `POST /transaksi/<id>/batal` menjalankan transaksi atomik (`BEGIN IMMEDIATE`) untuk mengubah status menjadi `DIBATALKAN` dan mengembalikan stok produk ke tabel `produk`.
8. **Laporan Stok Masuk & Stok Keluar (D.8):** Halaman `/stok` dan tabel `riwayat_stok` mencatat setiap mutasi stok dari penambahan produk, penyesuaian edit, penjualan kasir, pembatalan transaksi, serta form restok cepat.
9. **Halaman Pengaturan / Profil Toko (D.9):** Halaman `/pengaturan` menyimpan nama toko, alamat, nomor telepon, dan catatan kaki struk di tabel `pengaturan_toko`.
10. **Desain Antarmuka Tailwind CSS & Halaman Cetak Rapi (D.10 & D.11):** Mengrombak antarmuka sepenuhnya menggunakan **Tailwind CSS** dengan *Top-Dock Command Bar*, responsif di desktop maupun mobile (390px), memenuhi standar kontras WCAG AA dan aksesibilitas keyboard, serta `@media print` untuk cetak struk dan laporan.
11. **Validasi Form Lengkap (D.12):** Validasi format kode produk, panjang nama minimal, angka bulat non-negatif, rentang harga, diskon, dan kecukupan pembayaran.

---

## Perubahan Database (`schema.sql`)

- **`produk`:** Ditambahkan kolom `merek TEXT NOT NULL DEFAULT ''` dan `supplier TEXT NOT NULL DEFAULT ''`, serta index `idx_produk_harga`.
- **`transaksi`:** Ditambahkan kolom `subtotal_kotor`, `diskon`, `status` (`'SELESAI'` / `'DIBATALKAN'`), dan `dibatalkan_pada`, serta index `idx_transaksi_status`.
- **`pengaturan_toko`:** Tabel baru baris tunggal (`id = 1`) untuk menyimpan profil toko dan catatan struk.
- **`riwayat_stok`:** Tabel baru untuk audit trail stok masuk dan stok keluar (`produk_id`, `jenis`, `jumlah`, `stok_sebelum`, `stok_sesudah`, `keterangan`, `referensi_kode`, `created_at`).

---

## Query SQL Penting

1. **Daftar Produk + Kategori (`INNER JOIN` & Parameterized `LIKE`):**
   ```sql
   SELECT p.*, k.nama_kategori
   FROM produk p
   INNER JOIN kategori k ON p.kategori_id = k.id
   WHERE (p.kode_produk LIKE ? OR p.nama_produk LIKE ? OR p.merek LIKE ? OR p.supplier LIKE ?)
   ORDER BY p.nama_produk ASC;
   ```
2. **Lima Produk Terlaris (`SUM`, `GROUP BY`, `ORDER BY`, `LIMIT`):**
   ```sql
   SELECT d.produk_id, d.nama_produk, p.kode_produk,
          SUM(d.jumlah) AS total_terjual,
          SUM(d.subtotal) AS total_omzet
   FROM detail_transaksi d
   INNER JOIN transaksi t ON t.id = d.transaksi_id
   INNER JOIN produk p ON p.id = d.produk_id
   WHERE t.status = 'SELESAI'
   GROUP BY d.produk_id, d.nama_produk, p.kode_produk
   ORDER BY total_terjual DESC, total_omzet DESC
   LIMIT 5;
   ```
3. **Transaksi Atomik Checkout (`BEGIN IMMEDIATE`, `commit()`, `rollback()`):**
   Mengunci penulisan sejak pembacaan stok, menyimpan header `transaksi`, menyimpan snapshot `detail_transaksi`, lalu menjalankan `UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?`. Jika ada langkah yang gagal, `db.rollback()` membatalkan seluruh perubahan.
4. **Backup Konsisten:**
   Menggunakan `source.backup(destination)` dari `sqlite3.Connection.backup()`.

---

## Cara Instalasi dan Menjalankan

### Windows
```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Buka browser pada alamat: `http://127.0.0.1:5000`

---

## Pengujian dan Bukti

1. **Pengujian Otomatis (14 Skenario Wajib):**
   ```bash
   python tests_smartpos.py
   ```
   Semua 14 skenario pengujian (inisialisasi DB, seed idempoten, CRUD produk, penolakan kode duplikat, pencarian & filter harga, transaksi multi-item, pengurangan stok, penolakan stok/bayar kurang, rollback, snapshot detail transaksi, pembatalan transaksi, export Excel 3 sheet, backup SQLite, dan akses seluruh menu) berjalan dan lulus.
2. **Artefak Tersedia di Folder Project:**
   - `screenshots/` berisi hasil tangkapan layar aplikasi desktop dan mobile.
   - `exports/` berisi contoh file `.xlsx` hasil export laporan penjualan.
   - `backups/` berisi contoh file `.db` hasil `sqlite3.Connection.backup()`.

---

## Kendala dan Solusi

1. **Kendala:** Grafik pendapatan 7 hari awalnya menampilkan batang penuh saat nilai penjualan `Rp0` karena track latar belakang memiliki warna solid setinggi 100%.
   **Solusi:** Menghapus warna latar pada track batang sehingga hari dengan pendapatan `Rp0` benar-benar tampil setinggi 0px di atas garis sumbu.
2. **Kendala:** Tombol simpan transaksi di Kasir tetap terlihat aktif ketika nominal bayar lebih kecil dari total akhir.
   **Solusi:** Menambahkan sinkronisasi status `disabled` pada tombol submit serta pewarnaan semantik merah untuk indikator kekurangan bayar di `static/js/script.js`.

---

## Pembagian Tugas Anggota Kelompok

- `[Isi Nama Anggota 1]`: `[Isi pembagian tugas]`
- `[Isi Nama Anggota 2]`: `[Isi pembagian tugas]`

---

## Jawaban Pertanyaan Refleksi

1. **Mengapa harga pada `detail_transaksi` perlu disimpan ulang?**
   Karena harga dan nama produk pada master tabel `produk` dapat berubah di masa depan. Menyimpan snapshot `nama_produk` dan `harga_satuan` di `detail_transaksi` menjaga agar riwayat transaksi dan laporan keuangan lama tetap akurat sesuai kondisi saat pembelian terjadi.
2. **Apa perbedaan `commit()` dan `rollback()`?**
   `commit()` menyimpan seluruh perubahan dalam satu transaksi database secara permanen ke file SQLite, sedangkan `rollback()` membatalkan seluruh perubahan yang belum di-commit apabila terjadi error atau validasi gagal di tengah proses.
3. **Mengapa input pengguna harus menggunakan parameterized query?**
   Untuk mencegah serangan SQL Injection. Placeholder `?` memisahkan struktur perintah SQL dari data input pengguna sehingga karakter khusus seperti tanda kutip tidak dapat mengubah logika query.
4. **Mengapa stok harus diperiksa ulang di backend?**
   Karena validasi JavaScript di frontend dapat dimodifikasi atau dilewati oleh pengguna, dan stok bisa berubah oleh transaksi lain di saat bersamaan. Pemeriksaan di backend di dalam `BEGIN IMMEDIATE` menjamin integritas data.
5. **Apa manfaat `INNER JOIN` pada aplikasi ini?**
   Menghubungkan data antar tabel yang berelasi (seperti `produk` dengan `kategori`, atau `detail_transaksi` dengan `transaksi` dan `produk`) dalam satu query sehingga nama kategori atau kode produk dapat ditampilkan tanpa duplikasi data.
6. **Apa risiko menyalin database aktif menggunakan copy file biasa?**
   Jika proses penulisan atau transaksi sedang berlangsung, penyalinan file tingkat OS dapat menghasilkan file database yang korup atau tidak konsisten (sebagian halaman tertulis, sebagian belum). `sqlite3.Connection.backup()` menyalin halaman database secara aman dan konsisten.
7. **Fitur apa yang paling sulit dibuat dan mengapa?**
   Pembatalan transaksi (`POST /transaksi/<id>/batal`) dan checkout dengan diskon karena keduanya membutuhkan transaksi atomik (`BEGIN IMMEDIATE`), validasi beruntun di backend, serta sinkronisasi stok dan perhitungan ulang di antarmuka kasir agar tidak terjadi selisih data.
8. **Jika aplikasi dikembangkan untuk banyak kasir, apa yang perlu diperbaiki?**
   Perlu ditambahkan sistem autentikasi pengguna (login & role kasir/admin), kolom `kasir_id` pada tabel `transaksi`, manajemen sesi, serta konfigurasi mode `WAL` (`PRAGMA journal_mode=WAL`) atau migrasi ke database client-server (seperti PostgreSQL) untuk menangani konkurensi tulis tinggi.
