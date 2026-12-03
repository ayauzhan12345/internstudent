document.documentElement.classList.add('js');

const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// CSP (style-src 'self') inline style-ды бұғаттайды, сондықтан кідірісті JS арқылы береміз
document.querySelectorAll('[data-delay]').forEach((element) => {
  element.style.setProperty('--delay', `${element.dataset.delay}s`);
});

// Телефондағы мәзір
const menuButton = document.querySelector('.menu-button');
const menu = document.getElementById('menu');
menuButton?.addEventListener('click', () => {
  menuButton.setAttribute('aria-expanded', String(menu.classList.toggle('open')));
});

// Айналдырғанда мәзір жинақталады
const topbar = document.querySelector('.topbar');
const onScroll = () => {
  // екі шек: биіктік өзгергенде жыпылықтамас үшін
  if (window.scrollY > 60) topbar.classList.add('scrolled');
  else if (window.scrollY < 10) topbar.classList.remove('scrolled');
};
window.addEventListener('scroll', onScroll, { passive: true });
onScroll();

// Жою алдында растау
document.addEventListener('submit', (event) => {
  const text = event.target.dataset.confirm;
  if (text && !window.confirm(text)) event.preventDefault();
});

// Құпиясөзді көрсету
document.querySelectorAll('[data-show-password]').forEach((box) => {
  const fields = box.form.querySelectorAll('input[type="password"]');
  box.addEventListener('change', () => {
    fields.forEach((input) => { input.type = box.checked ? 'text' : 'password'; });
  });
});

// Блоктар экранға шыққанда пайда болады
function whenVisible(elements, action, threshold = 0.15) {
  const observer = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry) => {
      observer.unobserve(entry.target);
      action(entry.target);
    });
  }, { threshold });
  elements.forEach((element) => observer.observe(element));
}

if (!calm && 'IntersectionObserver' in window) {
  document.documentElement.classList.add('motion');
  whenVisible(document.querySelectorAll('[data-reveal]'), (element) => element.classList.add('in'), 0.1);

  // Сандар нөлден санап шығады
  whenVisible(document.querySelectorAll('[data-count]'), (element) => {
    const target = Number(element.dataset.count);
    const started = performance.now();
    const tick = (now) => {
      const part = Math.min(1, Math.max(0, (now - started - 500) / 1100));
      element.textContent = Math.round(target * (1 - (1 - part) ** 3));
      if (part < 1) requestAnimationFrame(tick);
    };
    element.textContent = '0';
    requestAnimationFrame(tick);
  });

  // Өтінім күйі бір-бірлеп жанады
  const track = document.querySelector('.track');
  if (track) {
    track.classList.add('waiting');
    whenVisible([track], () => {
      track.querySelectorAll('li').forEach((step, index) => {
        setTimeout(() => step.classList.add('on'), 350 + index * 900);
      });
    }, 0.55);
  }
}

// Бейдж: маятник сияқты тербеледі, басқанда аударылады
const badge = document.querySelector('.pass');
if (badge) {
  badge.addEventListener('click', () => {
    badge.setAttribute('aria-pressed', String(badge.getAttribute('aria-pressed') !== 'true'));
  });

  const swing = document.querySelector('.pass-swing');
  const hero = document.querySelector('.hero');
  if (!calm) {
    let angle = 7;
    let speed = 0;
    let frame = 0;
    let lastX = null;
    const step = () => {
      speed += -angle * 0.012;
      speed *= 0.975;
      angle = Math.max(-11, Math.min(11, angle + speed));
      swing.style.transform = `rotate(${angle.toFixed(3)}deg)`;
      if (Math.abs(angle) > 0.03 || Math.abs(speed) > 0.01) frame = requestAnimationFrame(step);
      else { frame = 0; swing.style.transform = ''; }
    };
    const wake = () => { if (!frame) frame = requestAnimationFrame(step); };
    hero.addEventListener('pointermove', (event) => {
      if (event.pointerType !== 'mouse') return;
      if (lastX !== null) speed += Math.max(-0.12, Math.min(0.12, (event.clientX - lastX) * 0.0025));
      lastX = event.clientX;
      wake();
    });
    hero.addEventListener('pointerleave', () => { lastX = null; });
    setTimeout(wake, 600);
  }
}

// Сурет ашылмаса (интернет жоқ т.б.), сызба суретке ауысады
function useFallback(img) {
  if (!img.dataset.fallback) return;
  img.src = img.dataset.fallback;
  delete img.dataset.fallback;
}
document.querySelectorAll('img[data-fallback]').forEach((img) => {
  img.addEventListener('error', () => useFallback(img));
  if (img.complete && img.naturalWidth === 0 && img.loading !== 'lazy') useFallback(img);
});

// Компаниялар қатары: батырмамен бір экранға жылжыту
const carousel = document.querySelector('.carousel');
if (carousel) {
  const buttons = document.querySelector('.carousel-buttons');
  const [back, next] = buttons.querySelectorAll('button');
  const update = () => {
    const end = carousel.scrollWidth - carousel.clientWidth;
    buttons.hidden = end < 8;
    back.disabled = carousel.scrollLeft < 8;
    next.disabled = carousel.scrollLeft > end - 8;
  };
  [back, next].forEach((button) => button.addEventListener('click', () => {
    carousel.scrollBy({ left: Number(button.dataset.slide) * carousel.clientWidth * 0.8, behavior: calm ? 'auto' : 'smooth' });
  }));
  carousel.addEventListener('scroll', update, { passive: true });
  window.addEventListener('resize', update);
  update();
}

// Галерея: сырты / іші / жұмыс орны бойынша сүзу
const filter = document.querySelector('.gallery-filter');
if (filter && filter.querySelectorAll('button').length > 2) {
  const gallery = document.querySelector('.gallery');
  const mosaic = gallery.classList.contains('gallery-mosaic');
  filter.hidden = false;
  filter.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const kind = button.dataset.kind;
    filter.querySelectorAll('button').forEach((item) => item.setAttribute('aria-pressed', String(item === button)));
    gallery.classList.toggle('gallery-mosaic', mosaic && !kind);
    gallery.querySelectorAll('figure').forEach((figure) => {
      figure.hidden = Boolean(kind) && figure.dataset.kind !== kind;
    });
  });
}

// Фотоны үлкейтіп көру (JavaScript жоқ болса, сілтеме суреттің өзін ашады)
const photos = document.querySelectorAll('a[data-lightbox]');
if (photos.length && window.HTMLDialogElement) {
  const box = document.createElement('dialog');
  box.className = 'lightbox';
  box.innerHTML = '<img alt=""><div class="lightbox-bar"><p></p><button type="button" class="button button-quiet">Жабу</button></div>';
  document.body.appendChild(box);
  const image = box.querySelector('img');
  box.querySelector('button').addEventListener('click', () => box.close());
  box.addEventListener('click', (event) => { if (event.target === box) box.close(); });
  photos.forEach((link) => link.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    image.src = link.href;
    image.alt = link.dataset.caption;
    box.querySelector('p').textContent = link.dataset.caption;
    box.showModal();
  }));
}

// Фото жүктеу: таңдалған суретті көрсету және тым үлкен файлды бірден ескерту
document.querySelectorAll('[data-photo-input]').forEach((field) => {
  const preview = field.form.querySelector('.upload-preview');
  const warning = field.form.querySelector('.upload-warning');
  field.addEventListener('change', () => {
    const file = field.files[0];
    const tooBig = Boolean(file) && file.size > Number(field.dataset.max);
    warning.hidden = !tooBig;
    warning.textContent = tooBig ? 'Бұл файл 8 МБ-тан үлкен. Кішірек фото таңдаңыз.' : '';
    field.setCustomValidity(tooBig ? warning.textContent : '');
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.hidden = !file || tooBig;
    if (file && !tooBig) preview.src = URL.createObjectURL(file);
  });
});

// Телефон нөмірін көшіру
document.querySelectorAll('[data-copy]').forEach((button) => {
  if (!navigator.clipboard) return;   // тек https не localhost-та бар
  button.hidden = false;
  const label = button.textContent;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = 'Көшірілді';
    } catch (error) {
      button.textContent = 'Көшірілмеді';
    }
    setTimeout(() => { button.textContent = label; }, 1800);
  });
});

// Сайт көмекшісі (чат)
const chat = document.getElementById('chat');
const toggle = document.querySelector('.chat-toggle');
const log = chat.querySelector('.chat-log');
const input = document.getElementById('chat-input');
const token = document.querySelector('meta[name="csrf-token"]').content;

function openChat(open) {
  chat.hidden = !open;
  toggle.setAttribute('aria-expanded', String(open));
  if (open) input.focus(); else toggle.focus();
}
toggle.addEventListener('click', () => openChat(chat.hidden));
chat.querySelector('.chat-close').addEventListener('click', () => openChat(false));
chat.addEventListener('keydown', (event) => { if (event.key === 'Escape') openChat(false); });

function addBubble(text, who) {
  const bubble = document.createElement('p');
  bubble.className = `bubble ${who}`;
  bubble.textContent = text;           // textContent: HTML ретінде орындалмайды
  log.appendChild(bubble);
  log.scrollTop = log.scrollHeight;
  return bubble;
}

function addTyping() {
  const bubble = addBubble('', 'bot');
  bubble.classList.add('typing');
  bubble.setAttribute('aria-label', 'Жауап жазылып жатыр');
  bubble.append(document.createElement('i'), document.createElement('i'), document.createElement('i'));
  log.scrollTop = log.scrollHeight;
  return bubble;
}

async function ask(question) {
  chat.querySelector('.chat-suggestions').hidden = true;   // жауапқа орын босату
  addBubble(question, 'me');
  const typing = addTyping();
  let answer;
  try {
    const request = fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
      body: JSON.stringify({ message: question }),
    });
    const [response] = await Promise.all([request, new Promise((done) => setTimeout(done, 450))]);
    answer = (await response.json()).answer;
  } catch (error) {
    answer = 'Жауап алу мүмкін болмады. Бетті жаңартып, қайта көріңіз.';
  }
  typing.remove();
  addBubble(answer, 'bot');
}

chat.querySelector('.chat-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  input.value = '';
  ask(question);
});
chat.querySelectorAll('.chat-suggestions button').forEach((button) => {
  button.addEventListener('click', () => ask(button.textContent.trim()));
});
