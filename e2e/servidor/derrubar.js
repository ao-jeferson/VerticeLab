// Apaga o servidor descartável com tudo o que há dentro. Também roda sozinho: npm run derrubar.
import { pathToFileURL } from 'node:url';
import { SERVIDOR } from './config.js';
import { docker, existe } from './docker.js';

export function derrubar() {
  if (!existe('container', SERVIDOR)) return;
  if (docker('inspect', '-f', '{{index .Config.Labels "verticelab.e2e"}}', SERVIDOR) !== '1') {
    throw new Error(`Já existe um container ${SERVIDOR} que não foi criado por estes testes. Nada foi apagado.`);
  }
  docker('rm', '-f', '-v', SERVIDOR);
}

export default function aoTerminar() {
  if (process.env.E2E_MANTER || process.env.E2E_REUSAR) console.log('\nServidor de teste mantido. Para apagar: npm run derrubar');
  else derrubar();
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) derrubar();
