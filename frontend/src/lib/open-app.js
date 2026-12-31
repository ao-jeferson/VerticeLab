// Cola entre a preferência salva e a abertura de container/app [C6][C21].
import { get } from 'svelte/store';
import { prefs } from './prefs.js';
import { isStandalone } from './pwa.js';
import { performOpen } from './open-behavior.js';

// panel: o que fazer quando a escolha é ficar no painel (detalhe do app).
export function openContainerApp({ url, name }, panel, explicit = false) {
  return performOpen({
    url,
    name,
    mode: get(prefs).openBehavior ?? 'auto',
    standalone: isStandalone(),
    panel,
    explicit,
  });
}

// [C21] Abertura pedida pelo menu ...: o modo escolhido ali manda,
// sem trocar a preferência salva nas Configurações.
export function openContainerAppAs({ url, name }, panel, mode) {
  return performOpen({ url, name, mode, standalone: isStandalone(), panel, explicit: true });
}
