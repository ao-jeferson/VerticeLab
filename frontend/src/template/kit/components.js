// Catálogo do UI Kit. A prévia é o próprio `code`, então o que se vê é o que se copia.
// Só HTML fixo, escrito aqui: nada que venha de API ou do usuário pode entrar neste arquivo.
export const COMPONENTS = [
  { id: 'botoes', name: 'Botões', use: 'Um primário por tela. Perigo só para o que não tem volta.', code: `<button class="vl-btn vl-btn-primary">Salvar</button>
<button class="vl-btn vl-btn-secondary">Cancelar</button>
<button class="vl-btn vl-btn-ghost">Ver mais</button>
<button class="vl-btn vl-btn-danger">Remover</button>` },
  { id: 'tamanhos', name: 'Tamanhos e estados de botão', use: 'Desabilite enquanto a ação roda, para não enviar duas vezes.', code: `<button class="vl-btn vl-btn-primary vl-btn-sm">Pequeno</button>
<button class="vl-btn vl-btn-primary">Padrão</button>
<button class="vl-btn vl-btn-primary vl-btn-lg">Grande</button>
<button class="vl-btn vl-btn-primary" disabled>Salvando…</button>` },
  { id: 'selos', name: 'Selos de estado', use: 'Sempre com texto: a cor sozinha não informa o estado.', code: `<span class="vl-badge vl-badge-green"><span class="vl-dot vl-dot-green"></span> Ativo</span>
<span class="vl-badge vl-badge-amber"><span class="vl-dot vl-dot-amber"></span> Atenção</span>
<span class="vl-badge vl-badge-red"><span class="vl-dot vl-dot-red"></span> Parado</span>` },
  { id: 'avisos', name: 'Avisos', use: 'Diga o que houve e o próximo passo.', code: `<div class="vl-alert vl-alert-blue"><strong>Nova versão.</strong> Reveja as mudanças antes de aplicar.</div>
<div class="vl-alert vl-alert-green"><strong>Pronto.</strong> O app foi publicado.</div>
<div class="vl-alert vl-alert-amber"><strong>Disco em 88%.</strong> Libere espaço ou troque a unidade.</div>
<div class="vl-alert vl-alert-red" role="alert"><strong>O container parou.</strong> Abra os logs para ver o motivo.</div>` },
  { id: 'campos', name: 'Campos de formulário', use: 'Rótulo sempre visível. O erro aparece junto do campo.', code: `<label class="vl-field">
  <span>Nome do app</span>
  <input class="vl-input" type="text" placeholder="audiobookshelf" />
  <small>Letras minúsculas, números e traço.</small>
</label>
<label class="vl-field">
  <span>Porta</span>
  <input class="vl-input" type="text" value="80 80" aria-invalid="true" />
  <small class="vl-error">Use um número de 1 a 65535.</small>
</label>` },
  { id: 'selecao', name: 'Seleção e chave liga/desliga', use: 'A chave vale na hora. Se precisa salvar, use uma caixa de seleção.', code: `<label class="vl-field">
  <span>Rede</span>
  <select class="vl-select"><option>bridge (padrão)</option><option>traefik-public</option></select>
</label>
<label class="vl-switch"><input type="checkbox" checked /> Reiniciar sozinho</label>` },
  { id: 'indicador', name: 'Indicador', use: 'Número grande, com unidade e contexto embaixo.', code: `<div class="vl-stat">
  <span>Memória</span>
  <strong>6,2 GB</strong>
  <small>de 16 GB · 39% em uso</small>
  <div class="vl-progress" role="progressbar" aria-label="Memória" aria-valuenow="39" aria-valuemin="0" aria-valuemax="100"><i style="width: 39%"></i></div>
</div>` },
  { id: 'menu', name: 'Menu', use: 'Para trocar de seção dentro de uma tela.', code: `<nav class="vl-menu">
  <button class="vl-menu-item active">Visão geral</button>
  <button class="vl-menu-item">Parâmetros</button>
  <button class="vl-menu-item">Logs</button>
</nav>` },
  { id: 'tabela', name: 'Tabela', use: 'Para comparar itens. No celular ela rola para o lado.', code: `<div class="vl-table-wrap">
  <table class="vl-table">
    <thead><tr><th>Container</th><th>Rede</th><th>Estado</th></tr></thead>
    <tbody>
      <tr><td><strong>jellyfin</strong></td><td>traefik-public</td><td><span class="vl-badge vl-badge-green">Ativo</span></td></tr>
      <tr><td><strong>n8n</strong></td><td>bridge</td><td><span class="vl-badge vl-badge-red">Parado</span></td></tr>
    </tbody>
  </table>
</div>` },
  { id: 'vazio', name: 'Tela vazia', use: 'Explique por que não há nada e ofereça a primeira ação.', code: `<div class="vl-empty">
  <strong>Nenhum app instalado</strong>
  <p>Os apps que você publicar pela Loja aparecem aqui.</p>
  <button class="vl-btn vl-btn-primary">Abrir a Loja</button>
</div>` },
];

const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** Busca por nome, orientação de uso ou classe, sem diferenciar acentos. */
export function searchComponents(query, list = COMPONENTS) {
  const q = plain(query.trim());
  return q ? list.filter((c) => plain(`${c.name} ${c.use} ${c.code}`).includes(q)) : list;
}
