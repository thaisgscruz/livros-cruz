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
})();
