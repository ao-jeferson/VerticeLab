// Notificações calculadas a partir de fontes reais: métricas do host, containers, rotas e log de atividade.
import { derived } from 'svelte/store';
import { system, containers, routes, activity } from './live.js';

export const notifications = derived(
  [system, containers, routes, activity],
  ([$system, $containers, $routes, $activity]) => {
    const items = [];
    const s = $system.data;
    if (s) {
      const disk = s.disks?.[0]?.percent ?? 0;
      const mem = s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
      if (disk > 85) items.push({ level: 'alerta', text: `Disco em ${disk}% de uso` });
      if (mem > 90) items.push({ level: 'alerta', text: `Memória em ${mem}% de uso` });
      if (s.temp_c != null && s.temp_c > 80) items.push({ level: 'alerta', text: `Temperatura em ${s.temp_c} °C` });
    }
    for (const c of $containers.data?.containers ?? []) {
      if (c.status !== 'running') items.push({ level: 'alerta', text: `Container ${c.name} está ${c.status}` });
    }
    for (const r of $routes.data?.routes ?? []) {
      if (!r.ok) items.push({ level: 'alerta', text: `Serviço ${r.name} não responde` });
    }
    for (const a of ($activity.data?.activity ?? []).slice(0, 10)) {
      items.push({ level: 'info', text: `${a.action}: ${a.detail}`, time: a.time });
    }
    return items;
  },
);
