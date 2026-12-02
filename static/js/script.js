document.addEventListener('DOMContentLoaded', () => {
  // Mobile navigation drawer with Escape support (R-03, R-32)
  const sidebar = document.getElementById('app-sidebar');
  const openBtn = document.getElementById('menu-toggle');
  const closeBtn = document.getElementById('sidebar-close');
  const backdrop = document.getElementById('drawer-backdrop');

  function setDrawer(open) {
    if (!sidebar || !backdrop || !openBtn) return;
    sidebar.classList.toggle('is-open', open);
    backdrop.classList.toggle('is-open', open);
    openBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open && closeBtn) closeBtn.focus();
  }

  if (openBtn) openBtn.addEventListener('click', () => setDrawer(true));
  if (closeBtn) closeBtn.addEventListener('click', () => setDrawer(false));
  if (backdrop) backdrop.addEventListener('click', () => setDrawer(false));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && sidebar && sidebar.classList.contains('is-open')) {
      setDrawer(false);
      if (openBtn) openBtn.focus();
    }
  });

  // Dismissible flash alerts
  document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const alertBox = btn.closest('.alert');
      if (alertBox) alertBox.remove();
    });
  });

  // Kasir Cart, Category Filter, Quick Cash Presets & Keyboard Shortcuts
  const checkoutForm = document.getElementById('checkout-form');
  if (!checkoutForm) return;

  const buttons = Array.from(document.querySelectorAll('.product-choice'));
  const categoryPills = document.querySelectorAll('.filter-pill');
  const searchInput = document.getElementById('kasir-search');
  const listEl = document.getElementById('cart-items');
  const subtotalEl = document.getElementById('cart-subtotal');
  const discountInput = document.getElementById('discount-input');
  const totalEl = document.getElementById('cart-total');
  const paymentInput = document.getElementById('payment');
  const changeEl = document.getElementById('cart-change');
  const dataEl = document.getElementById('cart-data');
  const submitBtn = document.getElementById('checkout-submit');
  const presetBtns = document.querySelectorAll('[data-cash-preset]');

  const cart = {};
  let activeCategory = 'ALL';
  const money = (n) => 'Rp' + Number(n || 0).toLocaleString('id-ID');

  function getTotals() {
    let subtotal = 0;
    Object.values(cart).forEach((item) => {
      subtotal += item.price * item.qty;
    });
    const discount = Math.max(0, Number(discountInput ? discountInput.value : 0) || 0);
    const total = Math.max(0, subtotal - discount);
    return { subtotal, discount, total };
  }

  function updateTotals() {
    const { subtotal, discount, total } = getTotals();
    const payment = Number(paymentInput ? paymentInput.value : 0) || 0;
    const hasItems = Object.keys(cart).length > 0;

    if (subtotalEl) subtotalEl.textContent = money(subtotal);
    if (totalEl) totalEl.textContent = money(total);

    if (changeEl) {
      changeEl.classList.remove('text-danger', 'text-success');
      if (!hasItems) {
        changeEl.textContent = money(0);
      } else if (discount > subtotal) {
        changeEl.textContent = 'Diskon melebihi subtotal';
        changeEl.classList.add('text-danger');
      } else if (payment < total) {
        changeEl.textContent = 'Kurang ' + money(total - payment);
        changeEl.classList.add('text-danger');
      } else {
        changeEl.textContent = money(payment - total);
        changeEl.classList.add('text-success');
      }
    }

    if (submitBtn) {
      submitBtn.disabled = !hasItems || discount > subtotal || payment < total;
    }
  }

  function syncProductCards() {
    buttons.forEach((btn) => {
      const id = btn.dataset.id;
      const qty = cart[id] ? cart[id].qty : 0;
      btn.classList.toggle('in-cart', qty > 0);
      const badge = btn.querySelector('.cart-qty-badge');
      if (badge) {
        if (qty > 0) {
          badge.textContent = `${qty}x`;
          badge.hidden = false;
        } else {
          badge.hidden = true;
        }
      }
    });
  }

  function drawCart() {
    listEl.innerHTML = '';
    const entries = Object.values(cart);
    if (!entries.length) {
      listEl.innerHTML = '<p class="text-muted" style="margin:6px 0;">Keranjang masih kosong. Pilih produk di sebelah kiri.</p>';
    } else {
      entries.forEach((item) => {
        const row = document.createElement('div');
        row.className = 'cart-line';

        const info = document.createElement('div');
        const nameEl = document.createElement('strong');
        nameEl.textContent = item.name;
        const metaEl = document.createElement('span');
        metaEl.className = 'sub-text num';
        metaEl.textContent = `${money(item.price)} x ${item.qty} = ${money(item.price * item.qty)}`;
        info.append(nameEl, metaEl);

        const controls = document.createElement('div');
        controls.className = 'cart-qty-controls';

        const decBtn = document.createElement('button');
        decBtn.type = 'button';
        decBtn.className = 'qty-btn';
        decBtn.dataset.action = 'dec';
        decBtn.dataset.id = item.id;
        decBtn.setAttribute('aria-label', `Kurangi jumlah ${item.name}`);
        decBtn.textContent = '-';

        const incBtn = document.createElement('button');
        incBtn.type = 'button';
        incBtn.className = 'qty-btn';
        incBtn.dataset.action = 'inc';
        incBtn.dataset.id = item.id;
        incBtn.setAttribute('aria-label', `Tambah jumlah ${item.name}`);
        incBtn.textContent = '+';

        const remBtn = document.createElement('button');
        remBtn.type = 'button';
        remBtn.className = 'btn btn-sm btn-danger';
        remBtn.dataset.action = 'remove';
        remBtn.dataset.id = item.id;
        remBtn.setAttribute('aria-label', `Hapus ${item.name} dari keranjang`);
        remBtn.textContent = 'Hapus';

        controls.append(decBtn, incBtn, remBtn);
        row.append(info, controls);
        listEl.append(row);
      });
    }

    dataEl.value = entries.map((i) => `${i.id}:${i.qty}`).join(',');
    syncProductCards();
    updateTotals();
  }

  function addProduct(btn) {
    const id = btn.dataset.id;
    if (!cart[id]) {
      cart[id] = {
        id,
        name: btn.dataset.name,
        price: Number(btn.dataset.price),
        qty: 0,
        stock: Number(btn.dataset.stock),
      };
    }
    if (cart[id].qty < cart[id].stock) {
      cart[id].qty += 1;
    }
    drawCart();
  }

  function filterCatalog() {
    const q = searchInput ? searchInput.value.trim().toLowerCase() : '';
    buttons.forEach((btn) => {
      const matchesCat = activeCategory === 'ALL' || btn.dataset.category === activeCategory;
      const matchesText = !q || (btn.dataset.search || '').toLowerCase().includes(q);
      const wrap = btn.closest('.product-choice-wrap');
      if (wrap) wrap.style.display = matchesCat && matchesText ? '' : 'none';
    });
  }

  buttons.forEach((btn) => btn.addEventListener('click', () => addProduct(btn)));

  categoryPills.forEach((pill) => {
    pill.addEventListener('click', () => {
      activeCategory = pill.dataset.category || 'ALL';
      categoryPills.forEach((p) => p.classList.toggle('is-active', p === pill));
      filterCatalog();
    });
  });

  if (searchInput) {
    searchInput.addEventListener('input', filterCatalog);
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        const visible = buttons.filter((b) => b.closest('.product-choice-wrap')?.style.display !== 'none');
        if (visible.length === 1) {
          addProduct(visible[0]);
          searchInput.select();
        }
      }
    });
  }

  // Shortcut '/' to focus Kasir search quickly
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
      if (searchInput) {
        e.preventDefault();
        searchInput.focus();
      }
    }
  });

  listEl.addEventListener('click', (e) => {
    const target = e.target.closest('button[data-action]');
    if (!target) return;
    const { action, id } = target.dataset;
    if (!cart[id]) return;
    if (action === 'inc' && cart[id].qty < cart[id].stock) {
      cart[id].qty += 1;
    } else if (action === 'dec') {
      cart[id].qty -= 1;
      if (cart[id].qty <= 0) delete cart[id];
    } else if (action === 'remove') {
      delete cart[id];
    }
    drawCart();
  });

  presetBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      if (!paymentInput) return;
      const val = btn.dataset.cashPreset;
      if (val === 'exact') {
        paymentInput.value = getTotals().total;
      } else {
        paymentInput.value = Number(val);
      }
      updateTotals();
    });
  });

  if (discountInput) discountInput.addEventListener('input', updateTotals);
  if (paymentInput) paymentInput.addEventListener('input', updateTotals);

  checkoutForm.addEventListener('submit', (e) => {
    const { subtotal, discount, total } = getTotals();
    const payment = Number(paymentInput ? paymentInput.value : 0) || 0;
    if (!Object.keys(cart).length || discount > subtotal || payment < total) {
      e.preventDefault();
    }
  });

  drawCart();
});
