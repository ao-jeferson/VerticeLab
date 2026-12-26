// Comandos do Docker local e de dentro do servidor descartável.
import { execFileSync, spawn } from 'node:child_process';
import { SERVIDOR } from './config.js';

export function docker(...args) {
  const opcoes = typeof args.at(-1) === 'object' ? args.pop() : {};
  try {
    return execFileSync('docker', args, { encoding: 'utf8', maxBuffer: 64 * 1024 ** 2, stdio: ['pipe', 'pipe', 'pipe'], ...opcoes })?.trim();
  } catch (e) {
    throw new Error(`docker ${args.slice(0, 4).join(' ')} falhou: ${(e.stderr || e.message).toString().trim().slice(-2000)}`);
  }
}

// Roda um comando no servidor descartável, que tem o próprio Docker.
export const noServidor = (...args) => docker('exec', SERVIDOR, ...args);

export const existe = (tipo, nome) => {
  try { docker(tipo, 'inspect', nome); return true; } catch { return false; }
};

// Leva imagens do Docker local para o do servidor, sem arquivo no meio.
export async function levarImagens(imagens) {
  const saida = spawn('docker', ['save', ...imagens], { stdio: ['ignore', 'pipe', 'pipe'] });
  const entrada = spawn('docker', ['exec', '-i', SERVIDOR, 'docker', 'load'], { stdio: ['pipe', 'ignore', 'pipe'] });
  saida.stdout.pipe(entrada.stdin);
  entrada.stdin.on('error', () => {}); // O motivo sai no código de saída do load.
  await Promise.all([saida, entrada].map((p, i) => new Promise((ok, falha) => {
    let erro = '';
    p.stderr.on('data', (d) => (erro += d));
    p.on('error', falha);
    p.on('close', (codigo) => (codigo ? falha(new Error(`docker ${i ? 'load' : 'save'}: ${erro.trim()}`)) : ok()));
  })));
}
