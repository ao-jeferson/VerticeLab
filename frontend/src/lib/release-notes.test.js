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

test('bloco de código fica escapado e sem formatação', () => {
  assert.equal(renderNotes('```\n**x** <b>\n```'), '<pre><code>**x** &lt;b&gt;</code></pre>');
});

test('links só com http, https ou mailto', () => {
  assert.equal(renderNotes('[site](https://ex.com/a?b=1)'),
    '<p><a href="https://ex.com/a?b=1" target="_blank" rel="noopener noreferrer">site</a></p>');
  assert.equal(renderNotes('[x](javascript:alert(1))'), '<p>[x](javascript:alert(1))</p>');
});

test('cores, citação, lista numerada, itálico e linha', () => {
  assert.equal(renderNotes('{{ok|pronto}} e *ênfase*'), '<p><span class="c-ok">pronto</span> e <em>ênfase</em></p>');
  assert.equal(renderNotes('> aviso'), '<blockquote><p>aviso</p></blockquote>');
  assert.equal(renderNotes('1. um\n2. dois'), '<ol><li>um</li><li>dois</li></ol>');
  assert.equal(renderNotes('---'), '<hr>');
});

test('títulos de nível 1 e 2 viram h3, nível 3 vira h4', () => {
  assert.equal(renderNotes('# A\n## B\n### C'), '<h3>A</h3><h3>B</h3><h4>C</h4>');
});
