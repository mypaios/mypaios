// static/js/welcomeStarters.js — ways to start, shown on the welcome screen.
// With models: shortcuts into tools that already exist in the sidebar.
// Without:     one click to find Ollama on this computer, or add an API key.
import modelsModule from './models.js';

const ICONS = {
  research: '<circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35M11 8v6M8 11h6"/>',
  file: '<path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  code: '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
  compare: '<rect x="3" y="4" width="7" height="16" rx="1"/><rect x="14" y="4" width="7" height="16" rx="1"/>',
  find: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3"/>',
};

// `target` is the existing control each shortcut presses.
const STARTERS = [
  { icon: 'research', label: 'Research a topic', hint: 'With sources', target: 'tool-research-btn' },
  { icon: 'file', label: 'Ask about a file', hint: 'PDF, image, video', target: 'overflow-attach-btn' },
  { icon: 'code', label: 'Work on code', hint: 'In your own folder', target: 'tool-code-btn' },
  { icon: 'compare', label: 'Compare models', hint: 'Side by side', target: 'tool-compare-btn' },
];

const box = document.getElementById('welcome-starters');

function button({ icon, label, hint }, onClick) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'starter';
  b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + ICONS[icon] + '</svg><span></span><small></small>';
  b.querySelector('span').textContent = label;
  b.querySelector('small').textContent = hint;
  b.addEventListener('click', () => onClick(b));
  return b;
}

function status(text) {
  let el = box.querySelector('.starter-status');
  if (!el) {
    el = document.createElement('div');
    el.className = 'starter-status';
    el.setAttribute('role', 'status');
    box.appendChild(el);
  }
  el.textContent = text;
}

async function findModels(btn) {
  btn.disabled = true;
  status('Looking for Ollama on this computer…');
  try {
    const res = await fetch('/api/model-endpoints/detect-ollama', { method: 'POST', credentials: 'same-origin' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const found = await res.json();
    if (!found.found) {
      status('Ollama is not running, or has no models yet. Start Ollama, then try again.');
      return;
    }
    // Reload so the chat picks up its new default model.
    window.location.reload();
  } catch (e) {
    status('Could not check for models (' + e.message + ').');
  } finally {
    btn.disabled = false;
  }
}

function render() {
  if (!box) return;
  box.replaceChildren();
  if (window._paiosHasModels) {
    for (const s of STARTERS) {
      const target = document.getElementById(s.target);
      // Skip tools hidden by the owner or not allowed for this user.
      if (!target || target.style.display === 'none') continue;
      box.appendChild(button(s, () => target.click()));
    }
  } else if (window._isAdmin) {
    box.append(
      button({ icon: 'find', label: 'Find my models', hint: 'Ollama on this computer' }, findModels),
      button({ icon: 'key', label: 'Add an API key', hint: 'OpenAI, Anthropic, Groq…' },
        () => document.getElementById('add-api-provider-btn')?.click()),
    );
  }
  box.hidden = !box.children.length;
}

document.addEventListener('paios:models', render);
if (window._paiosHasModels !== undefined || modelsModule.getCachedItems().length) render();
