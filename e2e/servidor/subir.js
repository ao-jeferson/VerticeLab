// Sobe um servidor VerticeLab descartável: um container com o próprio Docker dentro (Docker-in-Docker).
// O painel, os apps, /srv e os volumes ficam nele. Os containers do Docker local não são tocados.
import { randomBytes } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PAINEL, PORTA_APP, PORTA_PAINEL, RAIZ, SERVIDOR, SESSAO } from './config.js';
import { derrubar } from './derrubar.js';
import { docker, existe, levarImagens, noServidor } from './docker.js';

const AQUI = dirname(fileURLToPath(import.meta.url));
const DIND = 'docker:27-dind';
const REGISTRO = 'registry:2';
// Versão fixa: o catálogo pede `latest`, e o registro de dentro do servidor entrega esta.
const IMAGEM_APP = 'dullage/flatnotes:v5.5.4';
const INFRA = '/opt/VerticeLab/infra';
const HOSTS = ['git.e2e.test', 'api.open-meteo.com', 'geocoding-api.open-meteo.com', 'api.ipify.org', 'raw.githubusercontent.com',
  'ntfy.e2e.test', 'api.telegram.org', 'registry-1.docker.io'];
const COMANDOS_DO_HOST = ['hostnamectl', 'timedatectl', 'systemctl', 'systemd-run', 'journalctl', 'apt-get', 'apt-config'];

const passo = (texto) => console.log(`[servidor de teste] ${texto}`);

// Um contexto apontando para outra máquina criaria o servidor de teste nela.
function exigirDockerLocal() {
  const endereco = process.env.DOCKER_HOST || docker('context', 'inspect', '-f', '{{.Endpoints.docker.Host}}');
  if (!/^(unix|npipe):/.test(endereco)) throw new Error(`O Docker aponta para outra máquina (${endereco}). Os testes só rodam no Docker local.`);
}

async function esperar(texto, segundos, tentar) {
  const limite = Date.now() + segundos * 1000;
  for (;;) {
    let motivo = '';
    try { if (await tentar()) return; } catch (e) { motivo = e.message; }
    if (Date.now() > limite) throw new Error(`${texto} não ficou pronto em ${segundos} s. ${motivo}`);
    await new Promise((r) => setTimeout(r, 500));
  }
}

// As versões vêm do compose do projeto: o teste acompanha as atualizações dele.
function imagensDoCompose() {
  const compose = readFileSync(join(RAIZ, 'infra/docker-compose.yml'), 'utf8');
  const imagens = [...compose.matchAll(/^\s+image:\s*(\S+)/gm)].map((m) => m[1]);
  const achar = (trecho) => imagens.find((i) => i.includes(trecho)) ?? falta(trecho);
  return { reais: ['postgres', 'kopia'].map(achar), simuladas: ['komodo-core', 'komodo-periphery', 'mongo'].map(achar) };
}
const falta = (trecho) => { throw new Error(`infra/docker-compose.yml não tem mais a imagem ${trecho}. Ajuste e2e/servidor/subir.js.`); };

function construir() {
  let painel = process.env.E2E_IMAGEM_PAINEL;
  if (!painel) {
    painel = 'verticelab-e2e-base';
    passo('construindo a imagem do painel');
    docker('build', '-q', '-f', join(RAIZ, 'app/Dockerfile'), '-t', painel, RAIZ);
  }
  for (const alvo of ['painel', 'simulado']) {
    docker('build', '-q', '--build-arg', `PAINEL=${painel}`, '--target', alvo, '-t', `verticelab-e2e-${alvo}`, AQUI);
  }
}

// Só os arquivos do projeto: um infra/.env local, com segredos reais, nunca é copiado.
function copiarInfra() {
  noServidor('mkdir', '-p', `${INFRA}/traefik/letsencrypt`, '/srv/stacks', '/srv/backups');
  for (const nome of readdirSync(join(RAIZ, 'infra')).filter((n) => /^docker-compose.*\.yml$/.test(n))) {
    docker('cp', join(RAIZ, 'infra', nome), `${SERVIDOR}:${INFRA}/${nome}`);
  }
  docker('cp', join(RAIZ, 'infra/traefik/traefik.yml'), `${SERVIDOR}:${INFRA}/traefik/traefik.yml`);
  // As mesmas chaves que o install.sh gera, com segredos que só valem aqui.
  const segredo = () => randomBytes(24).toString('hex');
  const env = `VERTICELAB_HOST_INFRA=${INFRA}
DOMAIN=
LAN_IP=127.0.0.1
CLOUDFLARE_TUNNEL_TOKEN=
VERTICELAB_PG_PASSWORD=${segredo()}
KOMODO_PASSKEY=${segredo()}
KOMODO_INIT_ADMIN_USERNAME=admin
KOMODO_INIT_ADMIN_PASSWORD=${segredo()}
KOPIA_USER=admin
GIT_REPO_URL=
GIT_BRANCH=main
GIT_USER_NAME=VerticeLab Bot
GIT_USER_EMAIL=
GITHUB_TOKEN=
KOMODO_API_URL=http://verticelab-komodo-core:9120
KOMODO_API_KEY=
KOMODO_API_SECRET=
KOMODO_SYNC_NAME=
`;
  docker('exec', '-i', SERVIDOR, 'sh', '-c', `umask 077; cat > ${INFRA}/.env`, { input: env });
}

// A tela de administração usa systemd e apt, que esta máquina não tem.
function simularHost() {
  for (const comando of COMANDOS_DO_HOST) docker('cp', join(AQUI, 'host.sh'), `${SERVIDOR}:/usr/local/bin/${comando}`);
  noServidor('sh', '-c', `cd /usr/local/bin && chmod 755 ${COMANDOS_DO_HOST.join(' ')}
    mkdir -p /var/lib/apt/lists /usr/share/zoneinfo/America && touch /usr/share/zoneinfo/America/Recife`);
}

async function subir() {
  exigirDockerLocal();
  derrubar();
  if (existsSync(SESSAO)) rmSync(SESSAO);
  const { reais, simuladas } = imagensDoCompose();
  for (const imagem of [DIND, REGISTRO, IMAGEM_APP, ...reais]) {
    if (existe('image', imagem)) continue;
    passo(`baixando ${imagem}`);
    docker('pull', '-q', imagem);
  }
  construir();

  passo('iniciando o servidor');
  docker('run', '-d', '--privileged', '--name', SERVIDOR, '--label', 'verticelab.e2e=1', '--hostname', 'servidor-e2e',
    '-p', `127.0.0.1:${PORTA_PAINEL}:8000`, '-p', `127.0.0.1:${PORTA_APP}:${PORTA_APP}`,
    DIND, 'dockerd', '--host=unix:///var/run/docker.sock', '--registry-mirror=http://127.0.0.1:5000');
  await esperar('O Docker do servidor', 60, () => noServidor('docker', 'info', '-f', '{{.ServerVersion}}'));

  passo('levando as imagens');
  await levarImagens(['verticelab-e2e-painel', 'verticelab-e2e-simulado', REGISTRO, IMAGEM_APP, ...reais]);
  noServidor('docker', 'tag', 'verticelab-e2e-painel', 'verticelab-verticelab-ui');
  for (const imagem of simuladas) noServidor('docker', 'tag', 'verticelab-e2e-simulado', imagem);

  // Registro dentro do servidor: a instalação baixa a imagem de verdade, sem depender da internet.
  const local = '127.0.0.1:5000/dullage/flatnotes:latest';
  noServidor('docker', 'run', '-d', '--name', 'e2e-registro', '--network', 'host', REGISTRO);
  await esperar('O registro de imagens', 30, () => noServidor('wget', '-qO-', 'http://127.0.0.1:5000/v2/'));
  noServidor('docker', 'tag', IMAGEM_APP, local);
  noServidor('docker', 'push', '-q', local);
  noServidor('docker', 'rmi', local, IMAGEM_APP);

  noServidor('docker', 'network', 'create', 'proxy');
  // Com estes nomes na rede proxy, o painel chega aqui em vez de ir à internet.
  noServidor('docker', 'run', '-d', '--name', 'e2e-externos', '--network', 'proxy', '--add-host', 'e2e-registro:host-gateway', '-e', 'E2E_EXTERNOS=1',
    ...HOSTS.flatMap((h) => ['--network-alias', h]), 'verticelab-e2e-simulado');

  simularHost();
  passo('subindo a base do VerticeLab');
  copiarInfra();
  noServidor('docker', 'compose', '-f', `${INFRA}/docker-compose.yml`, '--env-file', `${INFRA}/.env`, 'up', '-d', '--no-build');
  await esperar('O painel', 90, async () => (await (await fetch(`${PAINEL}/api/setup/status`)).json()).db_ok);
  passo(`pronto em ${PAINEL}`);
}

export default async function antesDeTudo() {
  // Para escrever testes: usa o servidor que E2E_MANTER deixou, sem subir outro.
  if (process.env.E2E_REUSAR && existe('container', SERVIDOR)) return;
  try {
    await subir();
  } catch (e) {
    // O Playwright não chama o fim quando o começo falha.
    if (!process.env.E2E_MANTER) derrubar();
    throw e;
  }
}
