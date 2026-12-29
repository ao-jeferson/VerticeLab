// Ferramentas integradas opcionais: apps que o assistente de instalação e Configurações oferecem.
// Cada app sobe pelo mesmo caminho da Loja (compose do verticelab-catalogo, conferido antes de publicar).
// login: o que acontece com a senha. Vikunja aceita login externo só por OpenID ou LDAP, e o OpenTodo só
// tem conta própria com convite; o VerticeLab ainda não é provedor de login. Por isso ambos ficam "sem integração".
import { api, apiPost } from './api.js';
import { waitDeploy } from './deploy.js';
import { installStack } from './stack-install.js';

export const OPTIONAL_TOOLS = [
  {
    id: 'vikunja',
    name: 'Vikunja',
    summary: 'Listas e tarefas para você ou sua equipe, com projetos e prazos.',
    login: 'sem integração',
    loginNote: 'O Vikunja só aceita login externo por OpenID ou LDAP. O VerticeLab ainda não oferece nenhum dos dois, então a conta é do próprio Vikunja, criada na primeira abertura.',
    source: 'Compose em apps/vikunja no verticelab-catalogo (imagem vikunja/vikunja, conferida no registro). Licença do projeto: conferir no repositório oficial.',
  },
  {
    id: 'opentodo',
    name: 'OpenTodo',
    summary: 'Tarefas offline-first. Funciona sem internet e sincroniza quando volta.',
    login: 'sem integração',
    loginNote: 'O OpenTodo não tem login externo nem senha por variável. A primeira conta sai de um código no log, o cadastro fica fechado e as outras pessoas entram por convite.',
    source: 'Compose em apps/opentodo no verticelab-catalogo (imagem ghcr.io/opentodoapp/opentodo). Projeto em github.com/pixari/OpenTodo, licença AGPL-3.0.',
  },
];

// Instala as ferramentas marcadas, pelo mesmo caminho da Loja. Para no primeiro app que pede decisão da pessoa.
export function installOptionalTools(ids, { onStep } = {}) {
  return installStack(ids, { fetch: api, post: apiPost, wait: waitDeploy, onStep });
}
