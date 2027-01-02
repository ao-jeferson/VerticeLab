// Estados honestos do detalhe do app: métrica morta ("—") e erro cru ("HTTP 500")
// não aparecem. Aqui só a regra, sem tela; os textos vêm do i18n de quem chama.

// Classifica o erro da API (lib/api.js: Error com .status, ou texto solto de outra leitura).
// detail é o código/explicação para mostrar pequeno, nunca como mensagem principal.
export function classifyError(error) {
  const message = typeof error === 'string' ? error : error?.message ?? '';
  const status = typeof error === 'object' && error ? error.status : undefined;
  const http = message.match(/HTTP (\d{3})/);
  const code = status ?? (http ? Number(http[1]) : undefined);
  // "/api/...: HTTP 500" é o formato cru da API sem explicação: vira só o código.
  const rawHttp = /^\/\S*: HTTP \d{3}$/.test(message.trim()) || /^HTTP \d{3}$/.test(message.trim());
  const detail = rawHttp || http ? `HTTP ${code}` : message || undefined;
  if (code === 404) return { kind: 'notFound', status: code, detail };
  if (code === 401 || code === 403) return { kind: 'permission', status: code, detail };
  if (code >= 500) return { kind: 'server', status: code, detail };
  if (code) return { kind: 'detail', status: code, detail };
  if (/failed to fetch|network|load failed|fetch/i.test(message)) return { kind: 'network', detail: undefined };
  return { kind: 'detail', detail };
}

const NEXT_KEYS = {
  server: 'ap.err.nextServer',
  notFound: 'ap.err.nextNotFound',
  permission: 'ap.err.nextPermission',
  network: 'ap.err.nextNetwork',
  detail: 'ap.err.nextGeneric',
};

// Mensagem de gente + próximo passo; o código fica em detail, para texto pequeno.
// mainKey é a frase do contexto ("Não consegui diagnosticar agora." etc.).
export function friendlyError(error, tr, mainKey) {
  const { kind, status, detail } = classifyError(error);
  return { kind, status, message: tr(mainKey), next: tr(NEXT_KEYS[kind]), detail };
}

// Uso do app (CPU/memória/rede): parado não tem métrica, carregando não é "—",
// erro sem leitura é estado próprio e leitura vazia não vira tile morto.
export function usageState({ appState, data, error } = {}) {
  if (appState === 'stopped') return 'stopped';
  if (!data) return error ? 'error' : 'loading';
  const total = data.total ?? {};
  const main = data.containers?.find((c) => c.started_at);
  const has = total.cpu_percent != null || total.memory_bytes != null || total.rx_bytes != null || !!main;
  return has ? 'ready' : 'empty';
}

// Gráficos: sem nenhuma série não há gráfico, há estado vazio explicado.
export const hasChartData = (series) => Boolean(series?.cpu || series?.memory || series?.rx || series?.tx);
