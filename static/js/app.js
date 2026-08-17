(() => {
  document.querySelector('[data-menu-toggle]')?.addEventListener('click', () => {
    document.getElementById('sidebar')?.classList.toggle('open');
  });

  document.querySelectorAll('[data-dialog-open]').forEach((button) => {
    button.addEventListener('click', () => document.getElementById(button.dataset.dialogOpen)?.showModal());
  });
  document.querySelectorAll('[data-dialog-close]').forEach((button) => {
    button.addEventListener('click', () => button.closest('dialog')?.close());
  });
  document.querySelectorAll('dialog').forEach((dialog) => {
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close();
    });
  });
  document.querySelectorAll('.toast button').forEach((button) => {
    button.addEventListener('click', () => button.parentElement.remove());
  });
  document.querySelectorAll('[data-confirm]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
  document.querySelectorAll('[data-stock]').forEach((button) => {
    button.addEventListener('click', () => {
      const book = JSON.parse(button.dataset.stock);
      document.getElementById('stock-title').textContent = book.title;
      document.getElementById('stock-form').action = `/books/${book.id}/stock`;
      document.getElementById('stock-dialog').showModal();
    });
  });

  const isbnForm = document.getElementById('isbn-form');
  const isbnInput = document.getElementById('isbn');
  const status = document.getElementById('lookup-status');
  const resultForm = document.getElementById('book-result');

  async function identify(rawValue) {
    if (!isbnInput || !status || !resultForm) return;
    const isbn = String(rawValue || '').replace(/[^0-9Xx]/g, '');
    isbnInput.value = isbn;
    status.className = 'lookup-status loading';
    status.textContent = 'Consultando os dados do livro…';
    resultForm.hidden = true;
    try {
      const response = await fetch(`/api/isbn/${encodeURIComponent(isbn)}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || 'Não foi possível identificar o livro.');
      const book = data.book;
      document.getElementById('result-title').value = book.title;
      document.getElementById('result-title-text').textContent = book.title;
      document.getElementById('result-author').value = book.author;
      document.getElementById('result-author-text').textContent = book.author;
      document.getElementById('result-isbn').value = book.isbn;
      document.getElementById('result-category').value = book.category;
      document.getElementById('result-niche').value = book.niche_id || '';
      document.getElementById('result-cover-url').value = book.cover_url || '';
      document.getElementById('result-year').value = book.published_year || '';
      const cover = document.getElementById('result-cover');
      cover.innerHTML = book.cover_url ? `<img src="${book.cover_url}" alt="Capa de ${escapeHtml(book.title)}">` : escapeHtml(book.title.charAt(0));
      status.className = 'lookup-status success';
      status.textContent = `Encontrado · Nicho sugerido: ${book.niche_code}`;
      resultForm.hidden = false;
    } catch (error) {
      status.className = 'lookup-status error';
      status.textContent = error.message;
    }
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>'"]/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
  }

  isbnForm?.addEventListener('submit', (event) => {
    event.preventDefault();
    identify(isbnInput.value);
  });

  const startButton = document.getElementById('start-camera');
  const stopButton = document.getElementById('stop-camera');
  const cameraCard = document.querySelector('.camera-card');
  const video = document.getElementById('camera');
  let stream = null;
  let scanTimer = null;

  async function stopCamera() {
    if (scanTimer) window.clearInterval(scanTimer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    if (video) video.srcObject = null;
    cameraCard?.classList.remove('video-active');
    if (startButton) startButton.hidden = false;
    if (stopButton) stopButton.hidden = true;
  }

  startButton?.addEventListener('click', async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      status.className = 'lookup-status error';
      status.textContent = 'Este navegador não permite acesso à câmera. Digite o ISBN manualmente.';
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: 'environment'}}});
      video.srcObject = stream;
      await video.play();
      cameraCard.classList.add('video-active');
      startButton.hidden = true;
      stopButton.hidden = false;
      if (!('BarcodeDetector' in window)) {
        status.className = 'lookup-status error';
        status.textContent = 'A câmera está ativa, mas este navegador não reconhece códigos automaticamente. Digite o ISBN manualmente.';
        return;
      }
      const detector = new BarcodeDetector({formats: ['ean_13', 'ean_8']});
      scanTimer = window.setInterval(async () => {
        try {
          const codes = await detector.detect(video);
          if (codes[0]?.rawValue) {
            await stopCamera();
            identify(codes[0].rawValue);
          }
        } catch (_) {}
      }, 650);
    } catch (_) {
      status.className = 'lookup-status error';
      status.textContent = 'Não foi possível usar a câmera. Verifique a permissão ou digite o ISBN.';
    }
  });
  stopButton?.addEventListener('click', stopCamera);
  window.addEventListener('beforeunload', stopCamera);

  document.querySelectorAll('[data-phone]').forEach((input) => {
    input.addEventListener('input', () => {
      const digits = input.value.replace(/\D/g, '').slice(0, 11);
      if (digits.length <= 2) input.value = digits;
      else if (digits.length <= 6) input.value = `(${digits.slice(0, 2)}) ${digits.slice(2)}`;
      else if (digits.length <= 10) input.value = `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
      else input.value = `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`;
    });
  });

  const clientQuery = document.getElementById('client-query');
  const clientResults = document.getElementById('client-results');
  const clientId = document.getElementById('client-id');
  const selectedClient = document.getElementById('selected-client');
  const newClientFields = document.getElementById('new-client-fields');
  let clientSearchTimer = null;

  function selectClient(client) {
    if (!clientId || !selectedClient) return;
    clientId.value = client.id;
    document.getElementById('selected-client-avatar').textContent = client.name.charAt(0).toUpperCase();
    document.getElementById('selected-client-name').textContent = client.name;
    document.getElementById('selected-client-phone').textContent = client.phone;
    selectedClient.hidden = false;
    if (clientQuery) clientQuery.value = '';
    if (clientResults) clientResults.replaceChildren();
    if (newClientFields) newClientFields.hidden = true;
  }

  function renderClientResults(clients) {
    if (!clientResults) return;
    clientResults.replaceChildren();
    if (!clients.length) {
      const empty = document.createElement('p');
      empty.className = 'client-result-empty';
      empty.textContent = 'Nenhum cliente encontrado. Confira o celular ou cadastre um novo.';
      clientResults.appendChild(empty);
      return;
    }
    clients.forEach((client) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'client-result';
      const text = document.createElement('span');
      const name = document.createElement('strong');
      const phone = document.createElement('small');
      name.textContent = client.name;
      phone.textContent = `${client.phone} · ${client.active_loans || 0} locação(ões) em aberto`;
      text.append(name, phone);
      const arrow = document.createElement('i');
      arrow.textContent = 'Selecionar →';
      button.append(text, arrow);
      button.addEventListener('click', () => selectClient(client));
      clientResults.appendChild(button);
    });
  }

  clientQuery?.addEventListener('input', () => {
    window.clearTimeout(clientSearchTimer);
    const query = clientQuery.value.trim();
    if (query.length < 2) {
      clientResults?.replaceChildren();
      return;
    }
    clientSearchTimer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/api/clients?q=${encodeURIComponent(query)}`);
        const data = await response.json();
        renderClientResults(data.clients || []);
      } catch (_) {
        if (clientResults) clientResults.textContent = 'Não foi possível consultar os clientes.';
      }
    }, 280);
  });

  document.getElementById('clear-client')?.addEventListener('click', () => {
    if (clientId) clientId.value = '';
    if (selectedClient) selectedClient.hidden = true;
    clientQuery?.focus();
  });
  document.getElementById('new-client-toggle')?.addEventListener('click', () => {
    if (clientId) clientId.value = '';
    if (selectedClient) selectedClient.hidden = true;
    if (newClientFields) newClientFields.hidden = !newClientFields.hidden;
    if (newClientFields && !newClientFields.hidden) document.getElementById('new-client-name')?.focus();
  });

  const monthNames = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto','Setembro','Outubro','Novembro','Dezembro'];
  const weekDays = ['Dom','Seg','Ter','Qua','Qui','Sex','Sáb'];

  function dateFromIso(iso) {
    const [year, month, day] = iso.split('-').map(Number);
    return new Date(year, month - 1, day);
  }

  function isoFromDate(value) {
    const year = value.getFullYear();
    const month = String(value.getMonth() + 1).padStart(2, '0');
    const day = String(value.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  function renderCalendars(data) {
    const container = document.getElementById('availability-calendars');
    if (!container) return;
    container.replaceChildren();
    const today = dateFromIso(data.today);
    const latestDue = data.loans.reduce((latest, loan) => loan.due_date > latest ? loan.due_date : latest, data.today);
    const end = dateFromIso(latestDue);
    let cursor = new Date(today.getFullYear(), today.getMonth(), 1);
    let monthCount = 0;
    while (cursor <= end && monthCount < 12) {
      const month = document.createElement('section');
      month.className = 'calendar-month';
      const heading = document.createElement('h3');
      heading.textContent = `${monthNames[cursor.getMonth()]} ${cursor.getFullYear()}`;
      const grid = document.createElement('div');
      grid.className = 'calendar-grid';
      weekDays.forEach((label) => {
        const cell = document.createElement('span');
        cell.className = 'weekday';
        cell.textContent = label;
        grid.appendChild(cell);
      });
      for (let blank = 0; blank < cursor.getDay(); blank += 1) {
        grid.appendChild(document.createElement('span'));
      }
      const days = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
      for (let day = 1; day <= days; day += 1) {
        const current = new Date(cursor.getFullYear(), cursor.getMonth(), day);
        const iso = isoFromDate(current);
        const cell = document.createElement('span');
        cell.className = 'calendar-day';
        cell.textContent = day;
        const activeLoans = data.loans.filter((loan) => iso >= data.today && iso <= loan.due_date);
        const isDue = data.loans.some((loan) => loan.due_date === iso);
        if (activeLoans.length) {
          cell.classList.add('occupied');
          cell.title = `${activeLoans.length} exemplar(es) em locação`;
        }
        if (isDue) cell.classList.add('due');
        if (iso === data.today) cell.classList.add('today');
        grid.appendChild(cell);
      }
      month.append(heading, grid);
      container.appendChild(month);
      cursor = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1);
      monthCount += 1;
    }
  }

  function renderAvailabilityLoans(data) {
    const container = document.getElementById('availability-loans');
    if (!container) return;
    container.replaceChildren();
    if (!data.loans.length) return;
    const heading = document.createElement('h3');
    heading.textContent = 'Devoluções previstas';
    container.appendChild(heading);
    data.loans.forEach((loan) => {
      const row = document.createElement('div');
      const client = document.createElement('span');
      const due = document.createElement('strong');
      client.textContent = loan.client_name;
      const [year, month, day] = loan.due_date.split('-');
      due.textContent = `${day}/${month}/${year}`;
      row.append(client, due);
      container.appendChild(row);
    });
  }

  document.querySelectorAll('[data-availability]').forEach((button) => {
    button.addEventListener('click', async () => {
      const dialog = document.getElementById('availability-dialog');
      const summary = document.getElementById('availability-summary');
      const title = document.getElementById('availability-title');
      dialog?.showModal();
      if (summary) summary.textContent = 'Carregando calendário…';
      try {
        const response = await fetch(`/api/books/${button.dataset.availability}/availability`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Não foi possível consultar a disponibilidade.');
        if (title) title.textContent = data.book.title;
        if (summary) summary.textContent = `${data.availability.label}. ${data.quantity_available} de ${data.quantity_total} exemplar(es) disponíveis agora.`;
        renderCalendars(data);
        renderAvailabilityLoans(data);
      } catch (error) {
        if (summary) summary.textContent = error.message;
      }
    });
  });
})();
