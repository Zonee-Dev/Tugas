-- Skema Database SmartPOS
-- Menggunakan SQLite3 langsung dengan constraint integritas referensial.
PRAGMA foreign_keys = ON;

-- Tabel kategori produk (1 kategori memiliki banyak produk)
CREATE TABLE IF NOT EXISTS kategori (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama_kategori TEXT NOT NULL UNIQUE
);

-- Tabel produk dengan field merek dan supplier (Pengembangan D.6)
CREATE TABLE IF NOT EXISTS produk (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode_produk TEXT NOT NULL UNIQUE,
    nama_produk TEXT NOT NULL,
    merek TEXT NOT NULL DEFAULT '',
    supplier TEXT NOT NULL DEFAULT '',
    kategori_id INTEGER NOT NULL,
    harga INTEGER NOT NULL CHECK (harga >= 0),
    stok INTEGER NOT NULL CHECK (stok >= 0),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (kategori_id) REFERENCES kategori(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- Tabel header transaksi dengan dukungan diskon (D.4) dan pembatalan aman (D.7)
CREATE TABLE IF NOT EXISTS transaksi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode_transaksi TEXT NOT NULL UNIQUE,
    tanggal_transaksi TEXT NOT NULL,
    subtotal_kotor INTEGER NOT NULL DEFAULT 0 CHECK (subtotal_kotor >= 0),
    diskon INTEGER NOT NULL DEFAULT 0 CHECK (diskon >= 0),
    total_harga INTEGER NOT NULL CHECK (total_harga >= 0),
    jumlah_bayar INTEGER NOT NULL CHECK (jumlah_bayar >= total_harga),
    kembalian INTEGER NOT NULL CHECK (kembalian >= 0),
    status TEXT NOT NULL DEFAULT 'SELESAI' CHECK (status IN ('SELESAI', 'DIBATALKAN')),
    dibatalkan_pada TEXT
);

-- Tabel detail transaksi menyimpan snapshot nama dan harga saat transaksi terjadi
CREATE TABLE IF NOT EXISTS detail_transaksi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaksi_id INTEGER NOT NULL,
    produk_id INTEGER NOT NULL,
    nama_produk TEXT NOT NULL,
    harga_satuan INTEGER NOT NULL CHECK (harga_satuan >= 0),
    jumlah INTEGER NOT NULL CHECK (jumlah > 0),
    subtotal INTEGER NOT NULL CHECK (subtotal >= 0),
    FOREIGN KEY (transaksi_id) REFERENCES transaksi(id) ON DELETE RESTRICT,
    FOREIGN KEY (produk_id) REFERENCES produk(id) ON DELETE RESTRICT
);

-- Tabel pengaturan / profil toko (Pengembangan D.9, baris tunggal id = 1)
CREATE TABLE IF NOT EXISTS pengaturan_toko (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nama_toko TEXT NOT NULL DEFAULT 'SmartPOS Nusantara',
    alamat TEXT NOT NULL DEFAULT 'Jl. Merdeka No. 12, Jakarta',
    telepon TEXT NOT NULL DEFAULT '021-5550199',
    catatan_struk TEXT NOT NULL DEFAULT 'Terima kasih telah berbelanja. Barang yang sudah dibeli tidak dapat ditukar.',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Tabel riwayat mutasi stok masuk & keluar (Pengembangan D.8)
CREATE TABLE IF NOT EXISTS riwayat_stok (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produk_id INTEGER NOT NULL,
    jenis TEXT NOT NULL CHECK (jenis IN ('MASUK', 'KELUAR')),
    jumlah INTEGER NOT NULL CHECK (jumlah > 0),
    stok_sebelum INTEGER NOT NULL CHECK (stok_sebelum >= 0),
    stok_sesudah INTEGER NOT NULL CHECK (stok_sesudah >= 0),
    keterangan TEXT NOT NULL DEFAULT '',
    referensi_kode TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (produk_id) REFERENCES produk(id) ON DELETE CASCADE
);

-- Index untuk mempercepat query pencarian, filter tanggal, dan JOIN
CREATE INDEX IF NOT EXISTS idx_transaksi_tanggal ON transaksi(tanggal_transaksi);
CREATE INDEX IF NOT EXISTS idx_transaksi_status ON transaksi(status);
CREATE INDEX IF NOT EXISTS idx_produk_kategori ON produk(kategori_id);
CREATE INDEX IF NOT EXISTS idx_produk_harga ON produk(harga);
CREATE INDEX IF NOT EXISTS idx_detail_transaksi ON detail_transaksi(transaksi_id);
CREATE INDEX IF NOT EXISTS idx_detail_produk ON detail_transaksi(produk_id);
CREATE INDEX IF NOT EXISTS idx_riwayat_stok_produk ON riwayat_stok(produk_id);
CREATE INDEX IF NOT EXISTS idx_riwayat_stok_tanggal ON riwayat_stok(created_at);
