"""Aplikasi web SmartPOS berbasis Flask dan SQLite3 tanpa ORM."""
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from database import get_db_connection, BASE_DIR

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")
EXPORT_DIR = BASE_DIR / "exports"
BACKUP_DIR = BASE_DIR / "backups"
EXPORT_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)

DEFAULT_STORE = {
    "nama_toko": "SmartPOS Nusantara",
    "alamat": "Jl. Merdeka No. 12, Jakarta",
    "telepon": "021-5550199",
    "catatan_struk": "Terima kasih telah berbelanja. Barang yang sudah dibeli tidak dapat ditukar.",
}


def rupiah(value):
    """Format integer Rupiah dengan pemisah ribuan titik."""
    return f"Rp{int(value or 0):,}".replace(",", ".")


def format_mtime(timestamp):
    """Format epoch timestamp file backup menjadi tanggal-jam lokal yang mudah dibaca."""
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


app.jinja_env.filters["rupiah"] = rupiah
app.jinja_env.filters["format_mtime"] = format_mtime


@app.context_processor
def inject_store_profile():
    """Menyediakan profil toko untuk sidebar, header, dan struk cetak di semua halaman."""
    if not (BASE_DIR / "database" / "smartpos.db").exists():
        return {"store": DEFAULT_STORE}
    db = get_db_connection()
    try:
        row = db.execute("SELECT * FROM pengaturan_toko WHERE id = 1").fetchone()
        return {"store": dict(row) if row else DEFAULT_STORE}
    except sqlite3.OperationalError:
        return {"store": DEFAULT_STORE}
    finally:
        db.close()


def read_int(form, field, label, minimum=0):
    """Membaca input integer dari form dengan validasi nilai minimum."""
    raw = (form.get(field) or "").strip()
    try:
        value = int(raw)
        if value < minimum:
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka bulat minimal {minimum}.")


def parse_optional_int(raw_value):
    """Mengubah string angka opsional menjadi integer, atau None jika kosong."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return None
    if not cleaned.isdigit():
        raise ValueError("Filter harga harus berupa angka bulat positif.")
    return int(cleaned)


@app.route("/")
def dashboard():
    db = get_db_connection()
    # Ringkasan inventaris produk
    stats = db.execute(
        "SELECT COUNT(*) AS total_produk, COALESCE(SUM(stok), 0) AS total_stok FROM produk"
    ).fetchone()

    today_dt = datetime.now().date()
    today = today_dt.strftime("%Y-%m-%d")

    # Ringkasan penjualan hari ini (hanya transaksi berstatus SELESAI)
    today_stats = db.execute(
        """SELECT COUNT(*) AS jumlah, COALESCE(SUM(total_harga), 0) AS pendapatan
        FROM transaksi
        WHERE date(tanggal_transaksi) = ? AND status = 'SELESAI'""",
        (today,),
    ).fetchone()

    # Produk dengan stok menipis (<= 5) menggunakan INNER JOIN ke kategori
    low_stock = db.execute(
        """SELECT p.*, k.nama_kategori
        FROM produk p
        INNER JOIN kategori k ON k.id = p.kategori_id
        WHERE p.stok <= 5
        ORDER BY p.stok ASC, p.nama_produk ASC"""
    ).fetchall()

    # Lima transaksi terbaru
    latest = db.execute(
        "SELECT * FROM transaksi ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5"
    ).fetchall()

    # Pengembangan D.2: Lima produk terlaris menggunakan SUM(), INNER JOIN, GROUP BY, ORDER BY, LIMIT
    top_products = db.execute(
        """SELECT d.produk_id, d.nama_produk, p.kode_produk,
                  SUM(d.jumlah) AS total_terjual,
                  SUM(d.subtotal) AS total_omzet
        FROM detail_transaksi d
        INNER JOIN transaksi t ON t.id = d.transaksi_id
        INNER JOIN produk p ON p.id = d.produk_id
        WHERE t.status = 'SELESAI'
        GROUP BY d.produk_id, d.nama_produk, p.kode_produk
        ORDER BY total_terjual DESC, total_omzet DESC
        LIMIT 5"""
    ).fetchall()

    # Pengembangan D.3: Ringkasan pendapatan 7 hari terakhir (di-reindex ke kalender penuh agar sumbu seragam)
    start_date = (today_dt - timedelta(days=6)).strftime("%Y-%m-%d")
    daily_rows = db.execute(
        """SELECT date(tanggal_transaksi) AS tanggal,
                  COUNT(*) AS jumlah_transaksi,
                  COALESCE(SUM(total_harga), 0) AS pendapatan
        FROM transaksi
        WHERE date(tanggal_transaksi) >= ? AND status = 'SELESAI'
        GROUP BY date(tanggal_transaksi)
        ORDER BY tanggal ASC""",
        (start_date,),
    ).fetchall()
    db.close()

    daily_map = {row["tanggal"]: dict(row) for row in daily_rows}
    daily_series = []
    max_revenue = 0
    for offset in range(6, -1, -1):
        day_obj = today_dt - timedelta(days=offset)
        iso_day = day_obj.strftime("%Y-%m-%d")
        entry = daily_map.get(iso_day, {"jumlah_transaksi": 0, "pendapatan": 0})
        rev = int(entry["pendapatan"])
        if rev > max_revenue:
            max_revenue = rev
        daily_series.append(
            {
                "tanggal": iso_day,
                "label": day_obj.strftime("%d/%m"),
                "jumlah_transaksi": int(entry["jumlah_transaksi"]),
                "pendapatan": rev,
            }
        )

    for item in daily_series:
        item["persen"] = round((item["pendapatan"] / max_revenue) * 100) if max_revenue > 0 else 0

    return render_template(
        "dashboard.html",
        title="Dashboard | SmartPOS",
        stats=stats,
        today_stats=today_stats,
        low_stock=low_stock,
        latest=latest,
        top_products=top_products,
        daily_series=daily_series,
        max_revenue=max_revenue,
    )


@app.route("/kategori")
def kategori():
    db = get_db_connection()
    # LEFT JOIN agar kategori yang belum memiliki produk tetap tampil dengan jumlah 0
    rows = db.execute(
        """SELECT k.*, COUNT(p.id) AS jumlah_produk
        FROM kategori k
        LEFT JOIN produk p ON p.kategori_id = k.id
        GROUP BY k.id
        ORDER BY k.nama_kategori ASC"""
    ).fetchall()
    db.close()
    return render_template("kategori.html", title="Kategori | SmartPOS", categories=rows)


@app.post("/kategori/tambah")
def kategori_tambah():
    name = request.form.get("nama_kategori", "").strip()
    if len(name) < 2:
        flash("Nama kategori wajib diisi minimal 2 karakter.", "danger")
        return redirect(url_for("kategori"))
    db = get_db_connection()
    try:
        db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (name,))
        db.commit()
        flash("Kategori berhasil ditambahkan.", "success")
    except sqlite3.IntegrityError:
        flash("Nama kategori sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:category_id>")
def kategori_edit(category_id):
    name = request.form.get("nama_kategori", "").strip()
    if len(name) < 2:
        flash("Nama kategori wajib diisi minimal 2 karakter.", "danger")
        return redirect(url_for("kategori"))
    db = get_db_connection()
    try:
        db.execute("UPDATE kategori SET nama_kategori = ? WHERE id = ?", (name, category_id))
        db.commit()
        flash("Kategori berhasil diubah.", "success")
    except sqlite3.IntegrityError:
        flash("Nama kategori sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:category_id>")
def kategori_hapus(category_id):
    db = get_db_connection()
    used = db.execute(
        "SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (category_id,)
    ).fetchone()["jumlah"]
    if used:
        flash("Kategori tidak dapat dihapus karena masih digunakan produk.", "danger")
    else:
        db.execute("DELETE FROM kategori WHERE id = ?", (category_id,))
        db.commit()
        flash("Kategori berhasil dihapus.", "success")
    db.close()
    return redirect(url_for("kategori"))


def product_form(product=None, form_data=None):
    db = get_db_connection()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori ASC").fetchall()
    db.close()
    return render_template(
        "produk_form.html",
        title=("Edit Produk | SmartPOS" if product else "Tambah Produk | SmartPOS"),
        product=product,
        form_data=form_data,
        categories=categories,
    )


@app.route("/produk")
def produk():
    keyword = request.args.get("q", "").strip()
    category = request.args.get("kategori", "")
    low = request.args.get("stok_rendah", "")
    sort = request.args.get("sort", "nama")
    harga_min_raw = request.args.get("harga_min", "").strip()
    harga_max_raw = request.args.get("harga_max", "").strip()

    allowed = {
        "nama": "p.nama_produk ASC",
        "harga_asc": "p.harga ASC",
        "harga_desc": "p.harga DESC",
        "stok": "p.stok ASC",
    }
    clauses, params = [], []
    if keyword:
        # Pencarian mencakup kode, nama, merek, dan supplier (parameterized LIKE)
        clauses.append("(p.kode_produk LIKE ? OR p.nama_produk LIKE ? OR p.merek LIKE ? OR p.supplier LIKE ?)")
        like_kw = f"%{keyword}%"
        params.extend([like_kw, like_kw, like_kw, like_kw])
    if category.isdigit():
        clauses.append("p.kategori_id = ?")
        params.append(int(category))
    if low:
        clauses.append("p.stok <= 5")

    # Pengembangan D.1: Filter rentang harga dengan validasi backend
    try:
        harga_min = parse_optional_int(harga_min_raw)
        harga_max = parse_optional_int(harga_max_raw)
        if harga_min is not None and harga_max is not None and harga_min > harga_max:
            flash("Harga minimum tidak boleh melebihi harga maksimum.", "danger")
        else:
            if harga_min is not None:
                clauses.append("p.harga >= ?")
                params.append(harga_min)
            if harga_max is not None:
                clauses.append("p.harga <= ?")
                params.append(harga_max)
    except ValueError as err:
        flash(str(err), "danger")

    sql = "SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY " + allowed.get(sort, allowed["nama"])

    db = get_db_connection()
    products = db.execute(sql, params).fetchall()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori ASC").fetchall()
    db.close()

    return render_template(
        "produk.html",
        title="Produk | SmartPOS",
        products=products,
        categories=categories,
        q=keyword,
        selected_category=category,
        low=low,
        sort=sort,
        harga_min=harga_min_raw,
        harga_max=harga_max_raw,
    )


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET":
        return product_form()
    code = request.form.get("kode_produk", "").strip().upper()
    name = request.form.get("nama_produk", "").strip()
    brand = request.form.get("merek", "").strip()
    supplier = request.form.get("supplier", "").strip()
    try:
        if not re.fullmatch(r"[A-Z0-9_-]{2,24}", code):
            raise ValueError("Kode produk harus 2-24 karakter alfanumerik (huruf, angka, - atau _).")
        if len(name) < 2:
            raise ValueError("Nama produk wajib diisi minimal 2 karakter.")
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga", 0)
        stock = read_int(request.form, "stok", "Stok", 0)

        db = get_db_connection()
        try:
            cur = db.execute(
                """INSERT INTO produk (kode_produk, nama_produk, merek, supplier, kategori_id, harga, stok)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (code, name, brand, supplier, category, price, stock),
            )
            if stock > 0:
                log_stock_movement(
                    db, cur.lastrowid, "MASUK", stock, 0, stock,
                    "Stok awal produk baru", code
                )
            db.commit()
        finally:
            db.close()
        flash("Produk berhasil ditambahkan.", "success")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        msg = "Kode produk sudah terdaftar atau kategori tidak valid." if isinstance(error, sqlite3.IntegrityError) else str(error)
        flash("Gagal menambah produk: " + msg, "danger")
        return product_form(form_data=request.form)


@app.route("/produk/edit/<int:product_id>", methods=["GET", "POST"])
def produk_edit(product_id):
    db = get_db_connection()
    product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
    db.close()
    if not product:
        flash("Produk tidak ditemukan.", "danger")
        return redirect(url_for("produk"))
    if request.method == "GET":
        return product_form(product=product)

    name = request.form.get("nama_produk", "").strip()
    brand = request.form.get("merek", "").strip()
    supplier = request.form.get("supplier", "").strip()
    try:
        if len(name) < 2:
            raise ValueError("Nama produk wajib diisi minimal 2 karakter.")
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga", 0)
        stock = read_int(request.form, "stok", "Stok", 0)

        db = get_db_connection()
        try:
            db.execute(
                """UPDATE produk
                SET nama_produk = ?, merek = ?, supplier = ?, kategori_id = ?, harga = ?, stok = ?
                WHERE id = ?""",
                (name, brand, supplier, category, price, stock, product_id),
            )
            diff = stock - product["stok"]
            if diff != 0:
                log_stock_movement(
                    db,
                    product_id,
                    "MASUK" if diff > 0 else "KELUAR",
                    abs(diff),
                    product["stok"],
                    stock,
                    "Penyesuaian melalui edit produk",
                    product["kode_produk"],
                )
            db.commit()
        finally:
            db.close()
        flash("Produk berhasil diubah.", "success")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        flash("Gagal mengubah produk: " + str(error), "danger")
        return product_form(product=product, form_data=request.form)


@app.post("/produk/hapus/<int:product_id>")
def produk_hapus(product_id):
    db = get_db_connection()
    try:
        db.execute("DELETE FROM produk WHERE id = ?", (product_id,))
        db.commit()
        flash("Produk berhasil dihapus.", "success")
    except sqlite3.IntegrityError:
        flash("Produk tidak dapat dihapus karena sudah tercatat pada riwayat transaksi.", "danger")
    finally:
        db.close()
    return redirect(url_for("produk"))


@app.route("/kasir")
def kasir():
    db = get_db_connection()
    products = db.execute(
        """SELECT p.*, k.nama_kategori
        FROM produk p
        INNER JOIN kategori k ON k.id = p.kategori_id
        WHERE p.stok > 0
        ORDER BY p.nama_produk ASC"""
    ).fetchall()
    categories = db.execute("SELECT id, nama_kategori FROM kategori ORDER BY nama_kategori ASC").fetchall()
    db.close()
    return render_template("kasir.html", title="Kasir | SmartPOS", products=products, categories=categories)


@app.post("/kasir/checkout")
def checkout():
    db = None
    try:
        items = request.form.get("items", "")
        payment = read_int(request.form, "jumlah_bayar", "Jumlah bayar", 0)
        discount_raw = (request.form.get("diskon") or "0").strip()
        try:
            discount = int(discount_raw)
        except ValueError:
            raise ValueError("Diskon harus berupa angka bulat Rupiah.")
        if discount < 0:
            raise ValueError("Diskon tidak boleh bernilai negatif.")

        requested = {}
        for part in items.split(","):
            if part:
                pid_str, qty_str = part.split(":")
                pid, qty = int(pid_str), int(qty_str)
                requested[pid] = requested.get(pid, 0) + qty

        if not requested:
            raise ValueError("Keranjang masih kosong.")
        if any(qty <= 0 for qty in requested.values()):
            raise ValueError("Jumlah pembelian tidak valid.")

        db = get_db_connection()
        # Transaksi atomik: BEGIN IMMEDIATE mengunci penulisan sejak awal validasi stok
        db.execute("BEGIN IMMEDIATE")
        verified = []
        for pid, qty in requested.items():
            product = db.execute("SELECT * FROM produk WHERE id = ?", (pid,)).fetchone()
            if not product:
                raise ValueError("Produk tidak tersedia.")
            if product["stok"] < qty:
                raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi (tersedia {product['stok']}).")
            verified.append((product, qty))

        subtotal_kotor = sum(product["harga"] * qty for product, qty in verified)
        if discount > subtotal_kotor:
            raise ValueError("Diskon tidak boleh melebihi subtotal belanja.")
        total = subtotal_kotor - discount
        if payment < total:
            raise ValueError("Uang pembayaran kurang dari total akhir transaksi.")

        code = "TRX-" + datetime.now().strftime("%Y%m%d%H%M%S%f")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor = db.execute(
            """INSERT INTO transaksi
            (kode_transaksi, tanggal_transaksi, subtotal_kotor, diskon, total_harga, jumlah_bayar, kembalian, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'SELESAI')""",
            (code, now_str, subtotal_kotor, discount, total, payment, payment - total),
        )
        transaction_id = cursor.lastrowid

        for product, qty in verified:
            # Simpan snapshot nama_produk dan harga_satuan agar riwayat tidak berubah jika master produk diedit
            db.execute(
                """INSERT INTO detail_transaksi
                (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (transaction_id, product["id"], product["nama_produk"], product["harga"], qty, product["harga"] * qty),
            )
            # Atomic conditional UPDATE: stok hanya berkurang jika stok >= qty
            updated = db.execute(
                "UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?",
                (qty, product["id"], qty),
            )
            if updated.rowcount != 1:
                raise ValueError("Stok berubah saat proses checkout dan tidak mencukupi.")
            log_stock_movement(
                db,
                product["id"],
                "KELUAR",
                qty,
                product["stok"],
                product["stok"] - qty,
                f"Penjualan kasir {code}",
                code,
            )

        # commit() menyimpan header, detail, dan pengurangan stok secara bersamaan
        db.commit()
        flash("Transaksi berhasil disimpan.", "success")
        return redirect(url_for("transaksi_detail", transaction_id=transaction_id))
    except Exception as error:
        if db is not None:
            # rollback() membatalkan seluruh perubahan jika ada langkah yang gagal
            db.rollback()
        flash("Transaksi gagal: " + str(error), "danger")
        return redirect(url_for("kasir"))
    finally:
        if db is not None:
            db.close()


def transaction_filters():
    code = request.args.get("kode", "").strip()
    start = request.args.get("mulai", "").strip()
    end = request.args.get("sampai", "").strip()
    status = request.args.get("status", "").strip()
    clauses, params = [], []
    if code:
        clauses.append("kode_transaksi LIKE ?")
        params.append(f"%{code}%")
    if start:
        clauses.append("date(tanggal_transaksi) >= ?")
        params.append(start)
    if end:
        clauses.append("date(tanggal_transaksi) <= ?")
        params.append(end)
    if status in ("SELESAI", "DIBATALKAN"):
        clauses.append("status = ?")
        params.append(status)
    return code, start, end, status, clauses, params


@app.route("/transaksi")
def transaksi():
    code, start, end, status, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi" + ((" WHERE " + " AND ".join(clauses)) if clauses else "") + " ORDER BY tanggal_transaksi DESC, id DESC"
    db = get_db_connection()
    rows = db.execute(sql, params).fetchall()
    db.close()
    return render_template(
        "transaksi.html",
        title="Riwayat Transaksi | SmartPOS",
        transactions=rows,
        code=code,
        start=start,
        end=end,
        status=status,
    )


@app.route("/transaksi/<int:transaction_id>")
def transaksi_detail(transaction_id):
    db = get_db_connection()
    transaction = db.execute("SELECT * FROM transaksi WHERE id = ?", (transaction_id,)).fetchone()
    details = db.execute(
        """SELECT d.*, p.kode_produk
        FROM detail_transaksi d
        INNER JOIN produk p ON p.id = d.produk_id
        WHERE d.transaksi_id = ?""",
        (transaction_id,),
    ).fetchall()
    db.close()
    if not transaction:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi"))
    return render_template(
        "transaksi_detail.html",
        title=f"Struk {transaction['kode_transaksi']} | SmartPOS",
        transaction=transaction,
        details=details,
    )


@app.post("/transaksi/<int:transaction_id>/batal")
def transaksi_batal(transaction_id):
    """Pengembangan D.7: Membatalkan transaksi secara atomik dan mengembalikan stok produk."""
    db = get_db_connection()
    try:
        db.execute("BEGIN IMMEDIATE")
        trx = db.execute("SELECT * FROM transaksi WHERE id = ?", (transaction_id,)).fetchone()
        if not trx:
            raise ValueError("Transaksi tidak ditemukan.")
        if trx["status"] == "DIBATALKAN":
            raise ValueError("Transaksi ini sudah dibatalkan sebelumnya.")

        details = db.execute(
            "SELECT produk_id, jumlah FROM detail_transaksi WHERE transaksi_id = ?",
            (transaction_id,),
        ).fetchall()

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "UPDATE transaksi SET status = 'DIBATALKAN', dibatalkan_pada = ? WHERE id = ?",
            (now_str, transaction_id),
        )
        for item in details:
            prod = db.execute("SELECT stok FROM produk WHERE id = ?", (item["produk_id"],)).fetchone()
            stok_awal = prod["stok"] if prod else 0
            db.execute(
                "UPDATE produk SET stok = stok + ? WHERE id = ?",
                (item["jumlah"], item["produk_id"]),
            )
            log_stock_movement(
                db,
                item["produk_id"],
                "MASUK",
                item["jumlah"],
                stok_awal,
                stok_awal + item["jumlah"],
                f"Pengembalian stok batal transaksi {trx['kode_transaksi']}",
                trx["kode_transaksi"],
            )
        db.commit()
        flash("Transaksi berhasil dibatalkan dan stok produk telah dikembalikan.", "success")
    except Exception as error:
        db.rollback()
        flash("Gagal membatalkan transaksi: " + str(error), "danger")
    finally:
        db.close()
    return redirect(url_for("transaksi_detail", transaction_id=transaction_id))


def make_excel(rows, details, product_recap):
    """Membuat file Excel dengan 3 worksheet: Ringkasan Transaksi, Detail Penjualan, dan Rekap Per Produk."""
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Ringkasan Transaksi"
    detail_sheet = workbook.create_sheet("Detail Penjualan")
    recap_sheet = workbook.create_sheet("Rekap Per Produk")

    summary.append(["Nomor", "Kode Transaksi", "Tanggal", "Status", "Subtotal", "Diskon", "Total Harga", "Jumlah Bayar", "Kembalian"])
    for number, row in enumerate(rows, 1):
        summary.append([
            number,
            row["kode_transaksi"],
            row["tanggal_transaksi"],
            row["status"],
            row["subtotal_kotor"],
            row["diskon"],
            row["total_harga"],
            row["jumlah_bayar"],
            row["kembalian"],
        ])

    detail_sheet.append(["Kode Transaksi", "Tanggal", "Status", "Nama Produk", "Harga Satuan", "Jumlah", "Subtotal"])
    for row in details:
        detail_sheet.append(list(row))

    # Pengembangan D.5: Worksheet Rekap Penjualan Per Produk
    recap_sheet.append(["Kode Produk", "Nama Produk", "Jumlah Transaksi", "Total Terjual", "Total Penjualan"])
    for row in product_recap:
        recap_sheet.append(list(row))

    header_fill = PatternFill("solid", fgColor="142220")
    thin = Side(style="thin", color="D6D3CB")
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.border = Border(bottom=thin)
        for column in sheet.columns:
            max_len = max((len(str(c.value or "")) for c in column), default=10)
            sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(max_len + 3, 14), 30)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.border = Border(bottom=thin)

    if len(rows) > 0:
        for row in summary.iter_rows(min_row=2, min_col=5, max_col=9):
            for cell in row:
                cell.number_format = '"Rp"#,##0'
        total_row = summary.max_row + 2
        summary.cell(total_row, 6, "Total Pendapatan (Selesai)")
        summary.cell(total_row, 6).font = Font(bold=True)
        summary.cell(total_row, 7, f'=SUMIF(D2:D{summary.max_row},"SELESAI",G2:G{summary.max_row})')
        summary.cell(total_row, 7).number_format = '"Rp"#,##0'
        summary.cell(total_row, 7).font = Font(bold=True)

    if len(details) > 0:
        for row in detail_sheet.iter_rows(min_row=2, min_col=5, max_col=5):
            row[0].number_format = '"Rp"#,##0'
        for row in detail_sheet.iter_rows(min_row=2, min_col=7, max_col=7):
            row[0].number_format = '"Rp"#,##0'

    if len(product_recap) > 0:
        for row in recap_sheet.iter_rows(min_row=2, min_col=5, max_col=5):
            row[0].number_format = '"Rp"#,##0'
        recap_total_row = recap_sheet.max_row + 2
        recap_sheet.cell(recap_total_row, 3, "Total Keseluruhan")
        recap_sheet.cell(recap_total_row, 3).font = Font(bold=True)
        recap_sheet.cell(recap_total_row, 4, f"=SUM(D2:D{recap_sheet.max_row})")
        recap_sheet.cell(recap_total_row, 4).font = Font(bold=True)
        recap_sheet.cell(recap_total_row, 5, f"=SUM(E2:E{recap_sheet.max_row})")
        recap_sheet.cell(recap_total_row, 5).number_format = '"Rp"#,##0'
        recap_sheet.cell(recap_total_row, 5).font = Font(bold=True)

    filename = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"
    path = EXPORT_DIR / filename
    workbook.save(path)
    return filename


@app.route("/transaksi/export")
def export_excel():
    code, start, end, status, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi" + ((" WHERE " + " AND ".join(clauses)) if clauses else "") + " ORDER BY tanggal_transaksi DESC, id DESC"
    db = get_db_connection()
    rows = db.execute(sql, params).fetchall()
    ids = [row["id"] for row in rows]
    details = []
    product_recap = []
    if ids:
        placeholders = ",".join("?" * len(ids))
        details = db.execute(
            f"""SELECT t.kode_transaksi, t.tanggal_transaksi, t.status, d.nama_produk, d.harga_satuan, d.jumlah, d.subtotal
            FROM detail_transaksi d
            INNER JOIN transaksi t ON t.id = d.transaksi_id
            WHERE t.id IN ({placeholders})
            ORDER BY t.tanggal_transaksi DESC, d.id ASC""",
            ids,
        ).fetchall()
        product_recap = db.execute(
            f"""SELECT p.kode_produk, d.nama_produk,
                       COUNT(DISTINCT d.transaksi_id) AS jumlah_transaksi,
                       SUM(d.jumlah) AS total_terjual,
                       SUM(d.subtotal) AS total_penjualan
            FROM detail_transaksi d
            INNER JOIN transaksi t ON t.id = d.transaksi_id
            INNER JOIN produk p ON p.id = d.produk_id
            WHERE t.id IN ({placeholders}) AND t.status = 'SELESAI'
            GROUP BY d.produk_id, p.kode_produk, d.nama_produk
            ORDER BY total_terjual DESC, total_penjualan DESC""",
            ids,
        ).fetchall()
    db.close()
    filename = make_excel(rows, details, product_recap)
    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)


def log_stock_movement(db, product_id, jenis, jumlah, stok_sebelum, stok_sesudah, keterangan, referensi_kode=""):
    """Mencatat setiap mutasi stok masuk atau keluar ke tabel riwayat_stok (D.8)."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """INSERT INTO riwayat_stok
        (produk_id, jenis, jumlah, stok_sebelum, stok_sesudah, keterangan, referensi_kode, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (product_id, jenis, jumlah, stok_sebelum, stok_sesudah, keterangan, referensi_kode, now_str),
    )


@app.route("/stok")
def stok_laporan():
    """Pengembangan D.8: Laporan stok masuk dan stok keluar dengan filter."""
    jenis = request.args.get("jenis", "").strip()
    produk_id = request.args.get("produk_id", "").strip()
    start = request.args.get("mulai", "").strip()
    end = request.args.get("sampai", "").strip()

    clauses, params = [], []
    if jenis in ("MASUK", "KELUAR"):
        clauses.append("r.jenis = ?")
        params.append(jenis)
    if produk_id.isdigit():
        clauses.append("r.produk_id = ?")
        params.append(int(produk_id))
    if start:
        clauses.append("date(r.created_at) >= ?")
        params.append(start)
    if end:
        clauses.append("date(r.created_at) <= ?")
        params.append(end)

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    db = get_db_connection()
    logs = db.execute(
        f"""SELECT r.*, p.kode_produk, p.nama_produk
        FROM riwayat_stok r
        INNER JOIN produk p ON p.id = r.produk_id
        {where_sql}
        ORDER BY r.created_at DESC, r.id DESC
        LIMIT 200""",
        params,
    ).fetchall()
    summary = db.execute(
        f"""SELECT
            COALESCE(SUM(CASE WHEN r.jenis = 'MASUK' THEN r.jumlah ELSE 0 END), 0) AS total_masuk,
            COALESCE(SUM(CASE WHEN r.jenis = 'KELUAR' THEN r.jumlah ELSE 0 END), 0) AS total_keluar
        FROM riwayat_stok r
        {where_sql}""",
        params,
    ).fetchone()
    products = db.execute("SELECT id, kode_produk, nama_produk, stok FROM produk ORDER BY nama_produk ASC").fetchall()
    db.close()

    return render_template(
        "stok.html",
        title="Mutasi Stok | SmartPOS",
        logs=logs,
        summary=summary,
        products=products,
        jenis=jenis,
        selected_produk=produk_id,
        start=start,
        end=end,
    )


@app.post("/stok/tambah")
def stok_tambah():
    """Mencatat mutasi stok masuk (restok) atau stok keluar (koreksi/rusak) secara atomik."""
    db = None
    try:
        product_id = read_int(request.form, "produk_id", "Produk", 1)
        jenis = request.form.get("jenis", "").strip()
        if jenis not in ("MASUK", "KELUAR"):
            raise ValueError("Jenis mutasi harus MASUK atau KELUAR.")
        jumlah = read_int(request.form, "jumlah", "Jumlah", 1)
        keterangan = request.form.get("keterangan", "").strip()
        if not keterangan:
            keterangan = "Restok barang masuk" if jenis == "MASUK" else "Koreksi stok keluar"

        db = get_db_connection()
        db.execute("BEGIN IMMEDIATE")
        product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
        if not product:
            raise ValueError("Produk tidak ditemukan.")

        stok_sebelum = product["stok"]
        if jenis == "MASUK":
            stok_sesudah = stok_sebelum + jumlah
            db.execute("UPDATE produk SET stok = ? WHERE id = ?", (stok_sesudah, product_id))
        else:
            if stok_sebelum < jumlah:
                raise ValueError(f"Stok {product['nama_produk']} hanya tersisa {stok_sebelum}.")
            stok_sesudah = stok_sebelum - jumlah
            db.execute("UPDATE produk SET stok = ? WHERE id = ? AND stok >= ?", (stok_sesudah, product_id, jumlah))

        log_stock_movement(db, product_id, jenis, jumlah, stok_sebelum, stok_sesudah, keterangan, product["kode_produk"])
        db.commit()
        flash(f"Mutasi stok {jenis.lower()} ({product['nama_produk']}: {jumlah} unit) berhasil dicatat.", "success")
    except Exception as error:
        if db is not None:
            db.rollback()
        flash("Gagal mencatat mutasi stok: " + str(error), "danger")
    finally:
        if db is not None:
            db.close()
    return redirect(url_for("stok_laporan"))


@app.route("/pengaturan", methods=["GET", "POST"])
def pengaturan():
    """Pengembangan D.9: Halaman profil toko dan pengaturan catatan struk."""
    db = get_db_connection()
    if request.method == "POST":
        nama_toko = request.form.get("nama_toko", "").strip()
        alamat = request.form.get("alamat", "").strip()
        telepon = request.form.get("telepon", "").strip()
        catatan_struk = request.form.get("catatan_struk", "").strip()
        if len(nama_toko) < 2:
            flash("Nama toko wajib diisi minimal 2 karakter.", "danger")
        else:
            db.execute(
                """UPDATE pengaturan_toko
                SET nama_toko = ?, alamat = ?, telepon = ?, catatan_struk = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = 1""",
                (nama_toko, alamat, telepon, catatan_struk),
            )
            db.commit()
            flash("Profil toko berhasil diperbarui.", "success")
            db.close()
            return redirect(url_for("pengaturan"))
    row = db.execute("SELECT * FROM pengaturan_toko WHERE id = 1").fetchone()
    db.close()
    return render_template("pengaturan.html", title="Pengaturan Toko | SmartPOS", profile=row or DEFAULT_STORE)


@app.route("/backup")
def backup():
    files = sorted(
        [p for p in BACKUP_DIR.iterdir() if p.is_file() and p.suffix == ".db"],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return render_template("backup.html", title="Backup Database | SmartPOS", files=files)


@app.post("/backup/create")
def backup_create():
    filename = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"
    target = BACKUP_DIR / filename
    source = get_db_connection()
    destination = sqlite3.connect(target)
    try:
        # Menggunakan sqlite3.Connection.backup() agar salinan database konsisten
        source.backup(destination)
        flash("Backup database berhasil dibuat.", "success")
    finally:
        destination.close()
        source.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:filename>")
def backup_download(filename):
    if Path(filename).name != filename or not filename.endswith(".db"):
        return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
