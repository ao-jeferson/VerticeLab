// Instala as apps de uma stack, uma por vez, com a mesma conferência da Loja. Para no primeiro app
// que precisa de uma decisão da pessoa (variável obrigatória, confirmação de acesso ou dados, imagem sumida).
import { installDefaults, installPayload, missingRequired } from './store-install.js';

export async function installStack(apps, { fetch, post, wait, domain = '', onStep = () => {}, isCancelled = () => false }) {
  const done = [];
  const stop = (at, stopped) => ({ done, at, stopped });
  for (const id of apps) {
    if (isCancelled()) return stop(id, 'cancelado');
    onStep(id, 'lendo');
    let detail;
    try {
      detail = await fetch(`/api/catalog/${encodeURIComponent(id)}`);
    } catch {
      return stop(id, 'não está no catálogo');
    }
    if (detail.installed) {
      done.push({ id, state: 'já instalado' });
      continue;
    }
    const form = installDefaults(detail);
    if (missingRequired(detail, form).length) return stop(id, 'precisa de variáveis obrigatórias: instale pela Loja');
    const body = installPayload(detail, form, null, domain);
    try {
      onStep(id, 'conferindo');
      const check = await post('/api/publish/preview', body);
      if (check.errors?.length) return stop(id, 'o compose não passou na conferência');
      if (check.risks?.length || check.data_warning) return stop(id, 'precisa de confirmação de acesso ou de dados: instale pela Loja');
      if ((check.images ?? []).some((image) => image.state === 'missing')) return stop(id, 'imagem não encontrada no registro');
      onStep(id, 'publicando');
      const published = await post('/api/publish', body);
      if (published.update_id) {
        onStep(id, 'instalando');
        const deploy = await wait(published.update_id, () => !isCancelled());
        if (deploy.state !== 'ok') return stop(id, deploy.error || 'a instalação falhou');
      }
    } catch (error) {
      return stop(id, error.message || 'erro ao publicar');
    }
    done.push({ id, state: 'instalado' });
  }
  return stop('', '');
}
