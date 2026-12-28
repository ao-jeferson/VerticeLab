// Posições do diagrama de rede: uma linha por nível de dependência; cada pai centrado sobre os filhos.
// Quem não tem pai (ou aponta para algo que não existe) fica no topo. Pura, testável sem navegador.
export const NODE_W = 190;
export const NODE_H = 66;
export const GAP_X = 40;
export const GAP_Y = 70;

export function layoutDiagram(devices) {
  const ids = new Set(devices.map((d) => d.id));
  const children = new Map(devices.map((d) => [d.id, []]));
  const roots = [];
  for (const d of devices) {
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

  const nodes = devices
    .filter((d) => depth.has(d.id))
    .map((d) => ({ ...d, x: column.get(d.id), y: depth.get(d.id) }));
  const edges = nodes
    .filter((n) => n.parent && ids.has(n.parent))
    .map((n) => ({ from: n.parent, to: n.id }));
  const levels = depth.size ? Math.max(...depth.values()) + 1 : 1;
  return { nodes, edges, columns: Math.max(nextColumn, 1), levels };
}
