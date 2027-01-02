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
    summaryKey: 'su.toolVikunjaSummary',
    loginKey: 'su.toolNoIntegration',
    loginNoteKey: 'su.toolVikunjaLogin',
    sourceKey: 'su.toolVikunjaSource',
  },
  {
    id: 'opentodo',
    name: 'OpenTodo',
    summaryKey: 'su.toolOpenTodoSummary',
    loginKey: 'su.toolNoIntegration',
    loginNoteKey: 'su.toolOpenTodoLogin',
    sourceKey: 'su.toolOpenTodoSource',
  },
];

// Instala as ferramentas marcadas, pelo mesmo caminho da Loja. Para no primeiro app que pede decisão da pessoa.
export function installOptionalTools(ids, { onStep } = {}) {
  return installStack(ids, { fetch: api, post: apiPost, wait: waitDeploy, onStep });
}
