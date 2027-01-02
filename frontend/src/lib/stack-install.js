// Instala as apps de uma stack, uma por vez, com a mesma conferência da Loja. Para no primeiro app
// que precisa de uma decisão da pessoa (variável obrigatória, confirmação de acesso ou dados, imagem sumida).
import { installDefaults, installPayload, missingRequired } from './store-install.js';
import { DICT } from './i18n.js';
const pt = (key) => DICT['pt-BR'][key] ?? key;

export async function installStack(apps, { fetch, post, wait, domain = '', onStep = () => {}, isCancelled = () => false, tr = pt }) {
  const done = [];
  const stop = (at, stopped) => ({ done, at, stopped });
  for (const id of apps) {
    if (isCancelled()) return stop(id, tr('st.stack.cancelled'));
    onStep(id, tr('st.stack.step.reading'));
    let detail;
    try {
      detail = await fetch(`/api/catalog/${encodeURIComponent(id)}`);
    } catch {
      return stop(id, tr('st.stack.notInCatalog'));
    }
    if (detail.installed) {
      done.push({ id, state: 'já instalado' });
      continue;
    }
    const form = installDefaults(detail);
    if (missingRequired(detail, form).length) return stop(id, tr('st.stack.needsVars'));
    const body = installPayload(detail, form, null, domain);
    try {
      onStep(id, tr('st.stack.step.checking'));
      const check = await post('/api/publish/preview', body);
      if (check.errors?.length) return stop(id, tr('st.stack.composeFailed'));
      if (check.risks?.length || check.data_warning) return stop(id, tr('st.stack.needsConfirm'));
      if ((check.images ?? []).some((image) => image.state === 'missing')) return stop(id, tr('st.stack.imageMissing'));
      onStep(id, tr('st.stack.step.publishing'));
      const published = await post('/api/publish', body);
      if (published.update_id) {
        onStep(id, tr('st.stack.step.installing'));
        const deploy = await wait(published.update_id, () => !isCancelled());
        if (deploy.state !== 'ok') return stop(id, deploy.error || tr('st.stack.installFailed'));
      }
    } catch (error) {
      return stop(id, error.message || tr('st.stack.publishError'));
    }
    done.push({ id, state: 'instalado' });
  }
  return stop('', '');
}
