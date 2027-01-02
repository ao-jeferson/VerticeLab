// Regras do "Atualizar todos os apps". Os dados vêm de /api/app-updates/batch (prévia).
import { DICT } from './i18n.js';
const pt = (key) => DICT['pt-BR'][key] ?? key;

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
export function batchReview(body, tr = pt) {
  const n = body.apps.length;
  const risk = body.accept_data_loss.length;
  if (!n) return tr('av.update.batchNone');
  let text = n === 1 ? tr('av.update.batchOne') : tr('av.update.batchMany').replace('{count}', n);
  if (risk) text += risk === 1 ? tr('av.update.batchRiskOne') : tr('av.update.batchRiskMany').replace('{count}', risk);
  return text;
}
