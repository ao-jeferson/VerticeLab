// Texto de notas em HTML simples, com Markdown seguro. Escapa tudo antes: o texto vem de fora do painel.
// Aceita títulos (#, ##, ###), listas (- e 1.), citação (>), código em bloco (```) e em linha (`),
// negrito (**), itálico (*), links (http, https ou mailto), linha (---) e cores: {{ok|texto}}.
// Cores: ok, warn, danger, info, muted. Nada de HTML cru, nem script, nem link com outro protocolo.
import { get } from 'svelte/store';
import { locale } from './i18n.js';

const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const SAFE_URL = /^(https?:\/\/|mailto:)[^\s<>"]+$/i;
const COLORS = 'ok|warn|danger|info|muted';

// Dentro de um trecho que não é código: cores, links, negrito e itálico.
function rich(escaped) {
  return escaped
    .replace(new RegExp(`\\{\\{(${COLORS})\\|([^{}]+)\\}\\}`, 'g'), '<span class="c-$1">$2</span>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (all, label, url) =>
      SAFE_URL.test(url) ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>` : all)
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\*)/g, '$1<em>$2</em>');
}

// Código em linha fica intacto; o resto passa por rich().
function inline(s) {
  return s.split(/(`[^`]+`)/).map((part, i) => (i % 2 ? `<code>${escape(part.slice(1, -1))}</code>` : rich(escape(part)))).join('');
}

// Uma linha por bloco; itens de lista, citações e código se agrupam.
export function renderNotes(text) {
  const out = [];
  let list = null;
  let quote = [];
  let code = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  const flushQuote = () => {
    if (quote.length) out.push(`<blockquote>${quote.map((l) => `<p>${inline(l)}</p>`).join('')}</blockquote>`);
    quote = [];
  };
  for (const raw of String(text || '').split('\n')) {
    const line = raw.trimEnd();
    if (code !== null) {
      if (/^\s*```/.test(line)) { out.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`); code = null; }
      else code.push(raw);
      continue;
    }
    if (/^\s*```/.test(line)) { closeList(); flushQuote(); code = []; continue; }
    const cita = line.match(/^>\s?(.*)$/);
    if (cita) { closeList(); quote.push(cita[1]); continue; }
    flushQuote();
    if (/^\s*(---|\*\*\*)\s*$/.test(line)) { closeList(); out.push('<hr>'); continue; }
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const number = line.match(/^\s*\d+\.\s+(.*)$/);
    if (bullet || number) {
      const kind = bullet ? 'ul' : 'ol';
      if (list !== kind) { closeList(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${inline((bullet || number)[1])}</li>`);
      continue;
    }
    closeList();
    const head = line.match(/^(#{1,3})\s+(.*)$/);
    if (head) {
      const tag = head[1].length === 3 ? 'h4' : 'h3';
      out.push(`<${tag}>${inline(head[2])}</${tag}>`);
    } else if (line.trim()) {
      out.push(`<p>${inline(line.trim())}</p>`);
    }
  }
  if (code !== null) out.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`);
  closeList();
  flushQuote();
  return out.join('');
}

export function dateText(value) {
  if (!value) return '';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString(get(locale));
}
