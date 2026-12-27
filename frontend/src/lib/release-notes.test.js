import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderNotes, dateText } from './release-notes.js';

test('escapa HTML vindo do CHANGELOG', () => {
  assert.equal(renderNotes('<script>x</script>'), '<p>&lt;script&gt;x&lt;/script&gt;</p>');
});

test('monta títulos, listas, negrito e código', () => {
  const html = renderNotes('### Novidades\n- **Loja:** use `app`.\n- Outro\n\nTexto.');
  assert.equal(html, '<h4>Novidades</h4><ul><li><strong>Loja:</strong> use <code>app</code>.</li><li>Outro</li></ul><p>Texto.</p>');
});

test('data vazia ou inválida fica em branco', () => {
  assert.equal(dateText(''), '');
  assert.equal(dateText('não é data'), '');
});
