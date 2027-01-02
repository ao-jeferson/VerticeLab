// Ferramentas integradas opcionais: apps que o assistente de instalação e Configurações oferecem.
// Cada app sobe pelo mesmo caminho da Loja (compose do verticelab-catalogo, conferido antes de publicar).
// login: o que acontece com a senha. Vikunja aceita login externo só por OpenID ou LDAP, e o OpenTodo só
// tem conta própria com convite; o VerticeLab ainda não é provedor de login. Por isso ambos ficam "sem integrar".
import { api, apiPost } from './api.js';
import { waitDeploy } from './deploy.js';
import { installStack } from './stack-install.js';

export const OPTIONAL_TOOLS = [
  {
    id: 'vikunja',
    name: 'Vikunja',
    summaryKey: 'cfg.tools.vikunja.summary',
    loginKey: 'cfg.tools.noIntegration',
    loginNoteKey: 'cfg.tools.vikunja.loginNote',
    sourceKey: 'cfg.tools.vikunja.source',
  },
  {
    id: 'opentodo',
    name: 'OpenTodo',
    summaryKey: 'cfg.tools.opentodo.summary',
    loginKey: 'cfg.tools.noIntegration',
    loginNoteKey: 'cfg.tools.opentodo.loginNote',
    sourceKey: 'cfg.tools.opentodo.source',
  },
];

// Instala as ferramentas marcadas, pelo mesmo caminho da Loja. Para no primeiro app que pede decisão da pessoa.
export function installOptionalTools(ids, { onStep } = {}) {
  return installStack(ids, { fetch: api, post: apiPost, wait: waitDeploy, onStep });
}
