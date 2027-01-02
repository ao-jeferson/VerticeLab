// Regras do "Atualizar todos os apps". Os dados vêm de /api/app-updates/batch (prévia).
import { get } from 'svelte/store';
import { DICT, locale } from './i18n.js';

const trModule = (key, values = {}) => Object.entries(values).reduce(
  (out, [name, value]) => out.replaceAll(`{${name}}`, String(value)),
  DICT[get(locale)]?.[key] ?? DICT['pt-BR'][key] ?? key,
);

// Mudança de verdade: alguma imagem troca de versão. latest para latest é só
// a mesma etiqueta, não versão nova conhecida, e não entra na lista.
export const realChange = (row) => (row.changes ?? []).some((c) => c.from !== c.to);
export const visibleRows = (rows) => (rows ?? []).filter((r) => r.error || realChange(r));

// Um app entra por padrão quando nada impede: sem erro, sem falha anterior e sem dados dentro do container.
export const defaultOn = (row) => realChange(row) && !row.error && !row.failed_before && !row.unsafe.length;

// Um app pode ser marcado se a prévia não recusou: erro e falha anterior ficam de fora.
export const selectable = (row) => !row.error && !row.failed_before;

// O corpo do pedido: só o que a pessoa marcou, e a perda de dados só para quem aceitou.
export function batchBody(rows, selected, consent) {
  const chosen = rows.filter((r) => selected.includes(r.app));
  return {
    apps: chosen.map((r) => r.app).sort(),
    accept_data_loss: chosen.filter((r) => r.unsafe.length && consent.includes(r.app)).map((r) => r.app).sort(),
  };
}

// Frase da revisão antes de confirmar: quantos apps, e quantos com dados em risco.
export function batchReview(body, translator) {
  // $t da tela (lote 4) nao substitui {count}; o tr do modulo (lote 2) substitui.
  const tr = translator
    ? (key, values = {}) => Object.entries(values).reduce((out, [name, value]) => out.replaceAll(`{${name}}`, String(value)), translator(key))
    : trModule;
  const n = body.apps.length;
  const risk = body.accept_data_loss.length;
  if (!n) return tr('cfg.batch.none');
  let text = tr(n === 1 ? 'cfg.batch.reviewOne' : 'cfg.batch.reviewMany', { count: n });
  if (risk) text += tr(risk === 1 ? 'cfg.batch.riskOne' : 'cfg.batch.riskMany', { count: risk });
  return text;
}
