// Formatação dos dados do host, igual em todas as telas.

// Tempo ligado: com segundos no primeiro dia, para dar para ver que está vivo.
export function formatUptime(seconds) {
  if (!seconds) return '—';
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d) return `${d}d ${h}h ${m}min`;
  if (h) return `${h}h ${m}min`;
  return `${m}min ${Math.floor(seconds % 60)}s`;
}

const KINDS = [
  ['cpu', 'Processador'],
  ['disk', 'Discos'],
  ['memory', 'Memória'],
  ['gpu', 'Placa de vídeo'],
  ['other', 'Placa-mãe e outros'],
];

// Sensores agrupados por tipo e por origem (chip ou disco), na ordem de KINDS.
// titles opcional traduz os títulos por tipo (a tela passa os do idioma da conta).
export function groupSensors(sensors, titles = {}) {
  return KINDS.map(([kind, title]) => { title = titles[kind] ?? title;
    const sources = new Map();
    for (const s of sensors.filter((x) => x.kind === kind)) {
      const name = [s.source, s.device].filter(Boolean).join(' · ');
      if (!sources.has(name)) sources.set(name, []);
      sources.get(name).push(s);
    }
    return { kind, title, sources: [...sources].map(([name, items]) => ({ name, items })) };
  }).filter((g) => g.sources.length);
}

// Cor pela margem até o limite crítico do próprio sensor; sem ele, 90 °C.
export function tempLevel(s) {
  const crit = s.crit_c ?? s.max_c ?? 90;
  if (s.temp_c >= crit) return 'red';
  return s.temp_c >= crit - 10 ? 'amber' : 'green';
}

// Sem rótulo no driver, o nome é o do arquivo (temp1): troca por algo legível.
export function sensorLabel(s, siblings, labels = {}) {
  const index = /^temp(\d+)$/.exec(s.label)?.[1];
  if (!index) return s.label;
  if (siblings > 1) return (labels.sensor ?? 'Sensor {index}').replace('{index}', index);
  return labels.temperature ?? 'Temperatura';
}

// Volumes acima do limite, em todos os discos. Volume somente leitura não enche.
export function fullVolumes(disks, limit) {
  return (disks ?? []).flatMap((d) => (d.volumes.length ? d.volumes : [d])
    .filter((v) => !v.read_only && v.percent > limit)
    .map((v) => ({ device: d.device, mount: v.mount, percent: v.percent })));
}

export const TEST_LABELS = { short: 'Teste rápido', long: 'Teste completo' };

// Resumo do SMART em uma linha: cor e texto.
export function smartStatus(smart, labels = {}) {
  if (!smart) return ['', labels.reading ?? 'Lendo SMART…'];
  if (smart.state === 'standby') return ['', labels.standby ?? 'Em repouso'];
  if (smart.state === 'unsupported') return ['', labels.unsupported ?? 'SMART indisponível'];
  if (smart.state === 'error') return ['amber', labels.readFailed ?? 'Leitura SMART falhou'];
  if (smart.healthy === false) return ['red', labels.failurePredicted ?? 'SMART: falha prevista'];
  if (smart.healthy == null) return ['', labels.noVerdict ?? 'SMART sem veredito'];
  const bad = ['reallocated', 'pending', 'uncorrectable', 'media_errors'].some((k) => smart[k] > 0);
  return bad ? ['amber', labels.attention ?? 'SMART: atenção'] : ['green', labels.healthy ?? 'SMART: saudável'];
}
