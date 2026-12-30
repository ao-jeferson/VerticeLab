// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { formatWhen } from './versions.js';

export const FREQUENCIES = [
  { id: 'off', label: 'Sem agenda' },
  { id: 'daily', label: 'Todo dia' },
  { id: 'weekly', label: 'Todo domingo' },
];

const REASONS = {
  manual: 'Feito por você',
  agendado: 'Pela agenda',
  'antes de restaurar': 'Antes de restaurar',
  'antes de atualizar': 'Antes de atualizar',
};
export const reasonLabel = (snapshot) => REASONS[snapshot.tags?.motivo] ?? 'Backup';

export function formatSize(bytes) {
  if (bytes == null) return 'tamanho não calculado';
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
export function backupState({ last, last_ok: lastOk }) {
  if (!last) return { tone: 'amber', label: 'Nunca feito', detail: 'Os dados deste app não têm cópia.' };
  const kept = lastOk ? ` Último bom: ${formatWhen(lastOk.at)}.` : ' Ainda não há um backup bom.';
  if (last.state === 'failed') return { tone: 'red', label: 'Falhou', detail: `${formatWhen(last.at)}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: 'Com aviso', detail: `${formatWhen(last.at)}: ${last.message}.` };
  return { tone: 'green', label: 'Feito', detail: `${formatWhen(last.at)}, ${formatSize(last.size)}` };
}

// Resumo de todos os apps, para o Início.
export function backupSummary(apps = []) {
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length ? `${good.length} de ${apps.length} apps com backup` : 'Nenhum app com backup';
  const text = failed.length ? `Falhou em ${failed.map((a) => a.app).join(', ')}`
    : warned.length ? `Com aviso em ${warned.map((a) => a.app).join(', ')}`
    : newest ? `O mais recente é de ${formatWhen(newest)}` : 'Os dados dos apps não têm cópia.';
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  return { title, text, tone, badge: { red: 'Falha', green: 'Em dia', amber: 'Incompleto' }[tone] };
}

// Outros apps que param junto, por gravarem nas mesmas pastas.
export const othersPaused = (detail) => detail.pauses.filter((a) => a !== detail.app);

// O backup é de outra versão do app: mudou o compose no Git ou, com uma tag como latest, a imagem.
export function isOtherVersion(info, { version, images = {} }) {
  if (!info.version || !version) return false;
  const saved = Object.entries(info.images ?? {});
  return info.version !== version
    || saved.some(([name, ref]) => ref.includes('@') && images[name]?.includes('@') && ref !== images[name]);
}
