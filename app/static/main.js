document.documentElement.classList.add('js');

// Телефондағы мәзір
const menuButton = document.querySelector('.menu-button');
const menu = document.getElementById('menu');
menuButton?.addEventListener('click', () => {
  menuButton.setAttribute('aria-expanded', String(menu.classList.toggle('open')));
});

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
}

async function ask(question) {
  chat.querySelector('.chat-suggestions').hidden = true;   // жауапқа орын босату
  addBubble(question, 'me');
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
      body: JSON.stringify({ message: question }),
    });
    const data = await response.json();
    addBubble(data.answer, 'bot');
  } catch (error) {
    addBubble('Жауап алу мүмкін болмады. Бетті жаңартып, қайта көріңіз.', 'bot');
  }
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
