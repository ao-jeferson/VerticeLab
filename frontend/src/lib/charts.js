// Contas dos gráficos: escalas, marcas dos eixos e quebra da linha onde faltou leitura.
import { currentLocale } from './i18n.js';

// Topo do eixo e marcas em números redondos. base 1024 para bytes.
export function niceScale(max, count = 4, base = 10) {
  if (!(max > 0)) return { top: 1, ticks: [0, 1] };
  const unit = base === 1024 ? 1024 ** Math.floor(Math.log(max) / Math.log(1024)) : 1;
  const raw = max / unit / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * power >= raw * 0.999) * power;
  const steps = Math.ceil((max / unit / step) * 0.999);
  const ticks = Array.from({ length: steps + 1 }, (_, i) => Number((i * step).toPrecision(6)) * unit);
  return { top: ticks[ticks.length - 1], ticks };
}

// Marcas do eixo do tempo, no horário local: de 6 em 6 horas em um dia, uma por dia em uma semana.
export function timeTicks(start, end) {
  const daily = end - start > 2 * 86400;
  const d = new Date(start * 1000);
  d.setHours(daily ? 24 : Math.floor(d.getHours() / 6) * 6 + 6, 0, 0, 0);
  const ticks = [];
  while (d.getTime() / 1000 <= end) {
    ticks.push({
      t: d.getTime() / 1000,
      label: daily || d.getHours() === 0
        ? d.toLocaleDateString(currentLocale(), { day: '2-digit', month: '2-digit' })
        : `${d.getHours()}h`,
    });
    d.setHours(d.getHours() + (daily ? 24 : 6));
  }
  return ticks;
}

// Trechos seguidos de pontos. Um buraco (painel ou servidor desligado) não vira linha reta.
export function segments(points, step) {
  const out = [];
  for (const p of points) {
    const last = out[out.length - 1];
    if (last && p[0] - last[last.length - 1][0] <= step * 1.5) last.push(p);
    else out.push([p]);
  }
  return out;
}

// Ponto mais perto do instante t, ou null se não há leitura por perto.
export function nearest(points, t, step) {
  let best = null;
  for (const p of points) if (!best || Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
  return best && Math.abs(best[0] - t) <= step * 1.5 ? best : null;
}
