// Containers acessórios [C15]: banco, cache, fila e dependência de outro app não
// são app principal. A detecção usa evidência (imagem conhecida, serviço do
// Compose, projeto, rede compartilhada) e nunca esconde quem tem domínio próprio:
// pgAdmin com endereço continua app, Postgres publicado só por porta é acessório.

// Imagens de infraestrutura conhecidas, pelo nome final do repositório.
const INFRA = new Map(Object.entries({
  postgres: 'database', postgresql: 'database', postgis: 'database', pgvector: 'database',
  timescaledb: 'database', mysql: 'database', mariadb: 'database', percona: 'database',
  mongo: 'database', mongodb: 'database', couchdb: 'database', cassandra: 'database',
  clickhouse: 'database', influxdb: 'database', neo4j: 'database', qdrant: 'database',
  chroma: 'database', weaviate: 'database', milvus: 'database', elasticsearch: 'search',
  opensearch: 'search', meilisearch: 'search', typesense: 'search',
  redis: 'cache', valkey: 'cache', memcached: 'cache', dragonfly: 'cache',
  rabbitmq: 'queue', kafka: 'queue', redpanda: 'queue', nats: 'queue', mosquitto: 'queue',
  etcd: 'database', zookeeper: 'queue', 'pgvecto-rs': 'database', vectorchord: 'database',
}));

// Serviço do Compose que só faz sentido junto do app principal do projeto.
const SERVICE_KIND = new Map(Object.entries({
  db: 'database', database: 'database', postgres: 'database', postgresql: 'database',
  mysql: 'database', mariadb: 'database', mongo: 'database', mongodb: 'database',
  redis: 'cache', cache: 'cache', valkey: 'cache', memcached: 'cache',
  queue: 'queue', rabbitmq: 'queue', kafka: 'queue',
  worker: 'worker', scheduler: 'worker', cron: 'worker', migration: 'worker', migrate: 'worker', init: 'worker',
}));

export const imageBase = (image = '') =>
  image.split('@')[0].split('/').pop().split(':')[0].toLowerCase();

// Domínio próprio (https com nome, não IP:porta) é endereço de app de verdade.
export const hasOwnDomain = (c) =>
  /^https:\/\/(?!(\d{1,3}\.){3}\d{1,3}[:/])[^/]+/.test(c?.url ?? '');

const tokens = (name = '') => name.toLowerCase().split(/[-_]/).filter(Boolean);

/** Tipo de acessório pela imagem conhecida, ou null. */
export function infraKind(container) {
  const base = imageBase(container?.image);
  if (INFRA.has(base)) return INFRA.get(base);
  // Variantes publicadas com prefixo/sufixo: supabase/postgres, immich-postgres, redis-stack.
  for (const [name, kind] of INFRA) {
    if (tokens(base).includes(name)) return kind;
  }
  return null;
}

/**
 * Classifica cada container: { accessory, kind, parent } por nome.
 * Pai, nesta ordem: app principal do mesmo projeto Compose; projeto cujo nome
 * é prefixo do container (immich-postgres -> immich); único outro projeto na
 * mesma rede; a própria plataforma VerticeLab.
 */
export function classifyContainers(containers = []) {
  const byProject = new Map();
  for (const c of containers) {
    const project = c.project || 'avulso';
    if (!byProject.has(project)) byProject.set(project, []);
    byProject.get(project).push(c);
  }
  const mainOf = (list) =>
    list.find((c) => !infraKind(c) && hasOwnDomain(c))
    ?? list.find((c) => !infraKind(c) && c.url)
    ?? list.find((c) => !infraKind(c));

  const result = new Map();
  for (const c of containers) {
    const project = c.project || 'avulso';
    const siblings = (byProject.get(project) ?? []).filter((x) => x.name !== c.name);
    const siblingMain = project !== 'avulso' ? mainOf(siblings) : null;
    let kind = infraKind(c);
    // Nome terminado no serviço (immich-postgres) com imagem derivada desconhecida
    // também é evidência; redis-commander não termina em redis e fica de fora.
    if (!kind) kind = INFRA.get(tokens(c.name).at(-1)) ?? null;
    // Nome de serviço genérico só vira acessório com irmão principal no projeto:
    // um "worker" sozinho pode ser o app inteiro de alguém.
    if (!kind && siblingMain) kind = SERVICE_KIND.get((c.service || '').toLowerCase()) ?? null;
    if (!kind || hasOwnDomain(c)) {
      result.set(c.name, { accessory: false, kind: null, parent: null });
      continue;
    }
    let parent = null;
    if (project === 'verticelab') parent = 'VerticeLab';
    else if (siblingMain) parent = project;
    else {
      const prefix = [...byProject.keys()]
        .filter((p) => p !== 'avulso' && p !== project && tokens(c.name).join('-').startsWith(`${p}-`))
        .sort((a, b) => b.length - a.length)[0];
      if (prefix) parent = prefix;
      else {
        const nets = new Set(c.networks ?? []);
        const others = new Set(containers
          .filter((x) => x.name !== c.name && !infraKind(x) && (x.networks ?? []).some((n) => nets.has(n) && !/^(bridge|host|none)$/.test(n)))
          .map((x) => x.project || x.name));
        if (others.size === 1) parent = [...others][0];
      }
    }
    result.set(c.name, { accessory: true, kind, parent });
  }
  return result;
}
