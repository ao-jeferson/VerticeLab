// Valores do servidor descartável. Nada aqui é segredo: tudo existe só dentro dele.
import { fileURLToPath } from 'node:url';

export const RAIZ = fileURLToPath(new URL('../..', import.meta.url));
export const SESSAO = fileURLToPath(new URL('../.sessao/admin.json', import.meta.url));

export const SERVIDOR = 'verticelab-e2e';
export const PORTA_PAINEL = Number(process.env.E2E_PORTA || 18000);
// A mesma porta dentro e fora do servidor, para o link do app no painel abrir no navegador.
export const PORTA_APP = Number(process.env.E2E_PORTA_APP || 18081);
export const PAINEL = `http://127.0.0.1:${PORTA_PAINEL}`;

export const ADMIN = { usuario: 'teste', senha: 'senha-de-teste-1' };
export const SENHA_NOVA = 'senha-de-teste-2';

// Repositório e tokens do servidor Git simulado (servidor/simulado.py).
export const REPOSITORIO = 'https://git.e2e.test/apps.git';
export const TOKEN = 'token-de-teste-gravacao';
export const TOKEN_SO_LEITURA = 'token-de-teste-leitura';

export const APP = { id: 'flatnotes', nome: 'flatnotes', url: `http://127.0.0.1:${PORTA_APP}` };
export const NTFY = 'https://ntfy.e2e.test';
export const TOKEN_TELEGRAM = 'bot-de-teste';
