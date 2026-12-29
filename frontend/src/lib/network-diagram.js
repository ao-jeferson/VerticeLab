// Posições do diagrama de rede: uma linha por nível de dependência; cada pai centrado sobre os filhos.
// VMs e containers de um servidor ficam dentro da caixa dele, não como nós separados.
// Quem não tem pai (ou aponta para algo que não existe) fica no topo. Pura, testável sem navegador.
export const NODE_W = 190;
export const NODE_H = 66;
export const GAP_X = 40;
export const GAP_Y = 70;
const INSIDE_KINDS = new Set(['vm', 'container']);
const CHIP_H = 18;
const HEAD_H = 26;
// Switch: fileira de portas com 8, 16 ou 24 quadradinhos (até 12 por linha).
export const PORT_ROW_H = 16;
export const PORT_STEP = 15;
export function portCount(devices, sw) {
  const used = devices.filter((d) => d.parent === sw.id && d.port).map((d) => d.port);
  const top = Math.max(0, ...used);
  return Math.min(24, Math.max(8, Math.ceil(top / 8) * 8));
}

// Velocidade dos cabos: a largura da linha cresce com a velocidade.
export const SPEED_WIDTH = { '10G': 4.5, '2.5G': 3.2, '1G': 2.2, '100M': 1.4 };
// Uma cor por grupo (VLAN), na ordem em que aparecem; sem grupo, a cor neutra.
export const GROUP_COLORS = ['#3b82f6', '#f97316', '#a855f7', '#22c55e', '#eab308', '#06b6d4', '#ef4444', '#ec4899'];

export function groupColors(devices) {
  const names = [...new Set(devices.map((d) => d.group).filter(Boolean))].sort();
  return new Map(names.map((name, i) => [name, GROUP_COLORS[i % GROUP_COLORS.length]]));
}

export function layoutDiagram(devices) {
  const byId = new Map(devices.map((d) => [d.id, d]));
  // VMs e containers dentro de um servidor: viram itens da caixa, não nós do mapa.
  const inside = new Map();
  for (const d of devices) {
    const parent = byId.get(d.parent);
    if (INSIDE_KINDS.has(d.kind) && parent && parent.kind === 'server') {
      if (!inside.has(parent.id)) inside.set(parent.id, []);
      inside.get(parent.id).push(d);
    }
  }
  const outside = devices.filter((d) => !(INSIDE_KINDS.has(d.kind) && byId.get(d.parent)?.kind === 'server'));
  const ids = new Set(outside.map((d) => d.id));

  const children = new Map(outside.map((d) => [d.id, []]));
  const roots = [];
  for (const d of outside) {
    if (d.parent && ids.has(d.parent) && d.parent !== d.id) children.get(d.parent).push(d.id);
    else roots.push(d.id);
  }

  const column = new Map();
  const depth = new Map();
  let nextColumn = 0;

  function place(id, level) {
    depth.set(id, level);
    const kids = children.get(id).filter((k) => !depth.has(k));
    const cols = kids.map((k) => place(k, level + 1));
    if (cols.length) {
      column.set(id, (Math.min(...cols) + Math.max(...cols)) / 2);
    } else {
      column.set(id, nextColumn);
      nextColumn += 1;
    }
    return column.get(id);
  }

  for (const root of roots) if (!depth.has(root)) place(root, 0);

  const nodes = outside
    .filter((d) => depth.has(d.id))
    .map((d) => {
      const items = inside.get(d.id) ?? [];
      const ports = d.kind === 'switch' ? portCount(devices, d) : 0;
      const portRows = ports ? Math.ceil(ports / 12) : 0;
      const height = NODE_H + (items.length ? HEAD_H + CHIP_H * Math.ceil(items.length / 2) : 0)
        + (ports ? 2 + portRows * PORT_ROW_H + 4 : 0);
      return { ...d, x: column.get(d.id), y: depth.get(d.id), inside: items, height, ports };
    });
  const edges = nodes
    .filter((n) => n.parent && ids.has(n.parent))
    .map((n) => ({ from: n.parent, to: n.id, speed: n.speed, group: n.group, port: n.port, trunk: n.trunk }));
  const levels = depth.size ? Math.max(...depth.values()) + 1 : 1;
  // Altura de cada nível = a do nó mais alto dele; assim a caixa de um servidor não encosta nos de baixo.
  const levelHeights = Array.from({ length: levels }, (_, lv) =>
    Math.max(NODE_H, ...nodes.filter((n) => n.y === lv).map((n) => n.height)));
  return { nodes, edges, columns: Math.max(nextColumn, 1), levels, levelHeights };
}

// IPs que aparecem em mais de um aparelho: conflito que o inventário precisa avisar.
export function duplicateIps(devices) {
  const count = new Map();
  for (const d of devices) if (d.ip) count.set(d.ip, (count.get(d.ip) ?? 0) + 1);
  return new Set([...count].filter(([, n]) => n > 1).map(([ip]) => ip));
}
