// Lote 1 de i18n: Visão Geral + Operação/detalhes do host sem texto PT fixo.
// Texto visível dessas telas passa pelo $t (chaves ov./op.); datas e números
// seguem o idioma da conta ($locale), sem 'pt-BR' fixo nos arquivos do lote.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DICT } from './i18n.js';

const src = fileURLToPath(new URL('..', import.meta.url));
const read = (p) => readFileSync(join(src, p), 'utf8');

const LOTE = [
  'template/views/OverviewView.svelte',
  'template/views/OperationView.svelte',
  'components/ServersOverview.svelte',
  'components/HostMetricDetail.svelte',
  'components/SensorsDetail.svelte',
  'components/StorageDetail.svelte',
  'components/ContainerShortcuts.svelte',
  'components/PlatformStack.svelte',
  'components/AiExplain.svelte',
];

test('Visão Geral e Operação sem texto PT fixo (regressão i18n lote 1)', () => {
  const all = LOTE.map(read).join('\n');
  for (const fixed of [
    'Visão Geral</h1>', 'Visão operacional', 'Última atualização', 'Adicionar host',
    'Sem descrição do host', 'Fora do ar', 'Sem histórico', 'Sem modelo informado',
    'Ventoinha', 'Sem gráfico', 'Containers sem leitura', 'sem fonte no painel',
    'Nenhum outro host', 'Atividade da rede', 'Tráfego agregado', 'dias atrás',
    'Contêineres por host', 'em execução ·', 'Nenhum alerta ativo', 'Implantações recentes',
    'Backup e restauração', 'Último backup', 'Próximo backup', 'Última restauração',
    'Gerenciar backups', 'Restaurar backup', 'Ligado há', 'sem disco', 'sem sensor',
    'Carga 1 min', 'ver discos', 'Não foi possível ler o host', 'Containers por host',
    'Buscar container', 'Detalhes e controles de', 'Docker indisponível', 'Nenhum container.',
    'Explicar este alerta', 'Backups guardados', 'Crie um backup', 'Sua senha',
    'Restaurando…', '>Cancelar</button>', 'Filtrar por servidor', '>No ar<',
    'sem leitura de uso', '>Detalhes</button>', '>Configurações</button>',
    'Tempo ligado', 'containers em execução', 'abra Operação', 'Sensores de temperatura',
    'Lendo os sensores', 'não informa temperatura', 'Atualiza a cada 5 segundos',
    'title="Armazenamento"', 'ocupação pode estar desatualizada', 'somente leitura',
    'Sem volume montado', 'não oferece SMART', 'Teste SMART em andamento',
    'Nenhum teste SMART', 'Lendo os discos', 'Nenhum disco encontrado',
    'containers em execução</span>', 'Explicação da IA', 'Confira o texto antes',
    'Enviar para a IA', 'Resposta da IA', "toLocaleString('pt-BR'",
    "toLocaleTimeString('pt-BR'", "toLocaleDateString('pt-BR'",
  ]) {
    assert.ok(!all.includes(fixed), `texto fixo em português no lote 1: ${fixed}`);
  }
});

test('chaves ov./op. usadas no lote existem nos três dicionários, com os mesmos placeholders', () => {
  const all = LOTE.map(read).join('\n');
  const used = new Set([...all.matchAll(/\$t\('((?:ov|op)\.[^']+)'\)/g)].map((m) => m[1]));
  assert.ok(used.size > 150, `esperava >150 chaves ov./op. em uso, achei ${used.size}`);
  const placeholders = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
  for (const key of used) {
    for (const lang of ['pt-BR', 'en', 'es']) {
      assert.ok(DICT[lang][key], `${key} falta em ${lang}`);
    }
    assert.deepEqual(placeholders(DICT.en[key]), placeholders(DICT['pt-BR'][key]), `${key}: placeholders en ≠ pt-BR`);
    assert.deepEqual(placeholders(DICT.es[key]), placeholders(DICT['pt-BR'][key]), `${key}: placeholders es ≠ pt-BR`);
  }
  // Toda chave ov./op. do dicionário está traduzida (não é cópia do português no inglês).
  for (const key of Object.keys(DICT['pt-BR']).filter((k) => k.startsWith('ov.') || k.startsWith('op.'))) {
    assert.ok(DICT.en[key] && DICT.es[key], `${key} sem tradução`);
  }
  assert.equal(DICT.en['ov.offline'], 'Offline');
  assert.equal(DICT.es['op.storage'], 'Almacenamiento');
  assert.equal(DICT['pt-BR']['ov.noOtherHost'], 'Nenhum outro host cadastrado');
});
