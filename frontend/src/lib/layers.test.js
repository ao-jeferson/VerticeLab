import test from 'node:test';
import assert from 'node:assert/strict';
import { closeOnBack } from './layers.js';

function fakeWindow() {
  const stack = [{ vlRoute: 'inicio' }];
  let listeners = [];
  const history = {
    get state() { return stack.at(-1); },
    pushState(s) { stack.push(s); },
    replaceState(s) { stack[stack.length - 1] = s; },
    back() { stack.pop(); [...listeners].forEach((l) => l({ state: stack.at(-1) })); },
  };
  return { stack, history, addEventListener: (_, l) => listeners.push(l), removeEventListener: (_, l) => { listeners = listeners.filter((x) => x !== l); } };
}

test('Voltar fecha só a janela de cima', () => {
  const win = fakeWindow();
  const closed = [];
  const panel = closeOnBack(() => { closed.push('painel'); panel.release(); }, win);
  const search = closeOnBack(() => { closed.push('busca'); search.release(); }, win);
  win.history.back();
  assert.deepEqual(closed, ['busca']);
  win.history.back();
  assert.deepEqual(closed, ['busca', 'painel']);
  assert.equal(win.history.state.vlRoute, 'inicio');
});

test('fechar pelo X não volta no histórico; sair para outra tela não volta', () => {
  const win = fakeWindow();
  closeOnBack(() => {}, win).release();
  assert.equal(win.stack.length, 2);
  const panel = closeOnBack(() => {}, win);
  const search = closeOnBack(() => {}, win);
  search.leave(); search.release(); panel.release();
  assert.equal(win.stack.length, 4);
});

test('janela aberta a partir da busca continua aberta', () => {
  const win = fakeWindow();
  const search = closeOnBack(() => {}, win);
  search.leave();
  let open = true;
  closeOnBack(() => (open = false), win);
  search.release();
  assert.equal(open, true);
});
