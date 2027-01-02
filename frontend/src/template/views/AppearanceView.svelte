<script>
  import { onMount } from 'svelte';
  import { ImagePlus, Trash2, Sun, Moon, Check, Sparkles, Type, Eye, Image as ImageIcon } from 'lucide-svelte';
  import { themeState, resolvedTheme, ACCENT_COLORS, TEXT_COLORS, WALLPAPERS } from '../store.js';
  import Loading from '../../components/Loading.svelte';
  import { UPLOAD_PREFIX, uploadUrl, uploadWallpaper, listWallpapers, deleteWallpaper } from '../../lib/wallpaper-upload.js';
  import { t, locale } from '../../lib/i18n.js';
  import { LayoutDashboard, LayoutGrid } from 'lucide-svelte';

  export let embedded = false;
  let sent = [];
  let sending = false;
  let dragging = false;
  let uploadError = '';
  let removing = '';
  let fileInput;

  async function refresh() {
    try { sent = (await listWallpapers()).wallpapers; } catch { uploadError = $t('ap2.loadImagesError'); }
  }
  onMount(refresh);

  async function send(file) {
    if (!file || sending) return;
    sending = true;
    uploadError = '';
    try {
      const item = await uploadWallpaper(file);
      sent = [item, ...sent];
      setWallpaper(UPLOAD_PREFIX + item.id);
    } catch (e) {
      uploadError = e.message;
    } finally {
      sending = false;
      if (fileInput) fileInput.value = '';
    }
  }

  async function removeImage(id) {
    // O primeiro clique pede confirmação; o segundo remove.
    if (removing !== id) { removing = id; return; }
    removing = '';
    uploadError = '';
    try {
      await deleteWallpaper(id);
      sent = sent.filter((w) => w.id !== id);
      if ($themeState.wallpaperId === UPLOAD_PREFIX + id) setWallpaper('graphite');
    } catch (e) { uploadError = e.message; }
  }

  $: activeUrl = $themeState.wallpaperId?.startsWith(UPLOAD_PREFIX)
    ? uploadUrl($themeState.wallpaperId)
    : (WALLPAPERS.find((w) => w.id === $themeState.wallpaperId)?.url || '');
  $: previewDate = new Date().toLocaleDateString($locale, { weekday: 'long', day: 'numeric', month: 'long' });
  $: previewTime = new Date().toLocaleTimeString($locale, { hour: '2-digit', minute: '2-digit' });
  $: ratios = $resolvedTheme.ratios;
  $: adjusted = $resolvedTheme.adjusted;
  $: ratio = (n) => `${n.toLocaleString($locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}:1`;
  const isPreset = (list, hex) => list.some((c) => c.hex.toLowerCase() === hex.toLowerCase());

  function setMode(mode) {
    themeState.update((s) => ({ ...s, mode }));
  }

  function setShell(shell) {
    // Escolha registrada: passa a valer no lugar do padrao (redesenho).
    themeState.update((s) => ({ ...s, shell, shellChosen: true }));
  }

  function setIconStyle(iconStyle) {
    themeState.update((s) => ({ ...s, iconStyle }));
  }

  function setAccent(hex) {
    themeState.update((s) => ({ ...s, accent: hex }));
  }

  function setTextColor(hex) {
    themeState.update((s) => ({ ...s, textColor: hex }));
  }

  function setWallpaper(id) {
    themeState.update((s) => ({ ...s, wallpaperId: id }));
  }
</script>

<section class="page">
  {#if !embedded}
  <div class="page-head">
    <div>
      <h1>{$t('ap2.title')}</h1>
      <p>{$t('ap2.subtitle')}</p>
    </div>
  </div>
  {/if}

  <div class="appearance-grid">
    <div class="left-col">
      <div class="panel vl-glass preview">
        <div class="panel-title preview-head"><span class="ttl"><ImageIcon size={16} /> {$t('ap2.preview')}</span> <span class="live"><Eye size={13} /> {$t('ap2.live')}</span></div>
        <div class="preview-stage" style={activeUrl ? `background-image: url(${activeUrl})` : ''}>
          <div class="preview-veil" style={`--blur: ${Math.round($themeState.blur * 0.6)}px`}></div>
          <div class="preview-content">
            <div class="preview-clock"><strong>{previewTime}</strong><span>{previewDate}</span></div>
            <div class="preview-tiles">
              <div class="preview-tile vl-glass"><span>CPU</span><strong>12%</strong></div>
              <div class="preview-tile vl-glass"><span>{$t('ap2.memoryRam')}</span><strong>46%</strong></div>
              <div class="preview-tile vl-glass"><span>{$t('ap2.storage')}</span><strong>68%</strong></div>
            </div>
            <div class="preview-apps">
              {#each ['Plex', 'Jellyfin', 'Pi-hole', 'Docker', 'Nextcloud'] as name}
                <span class="preview-app vl-glass">{name}</span>
              {/each}
            </div>
          </div>
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title"><ImageIcon size={16} /> {$t('ap2.wallpaper')}</div>
        <div class="wp-grid">
          {#each WALLPAPERS as wp}
            <button
              class="wp-card"
              class:selected={$themeState.wallpaperId === wp.id}
              on:click={() => setWallpaper(wp.id)}
            >
              <div
                class="wp-thumb"
                style={wp.url
                  ? `background-image: url(${wp.url})`
                  : 'background: linear-gradient(135deg, #27272a, #18181b)'}
              >
                {#if $themeState.wallpaperId === wp.id}
                  <span class="wp-check"><Check size={14} /></span>
                {/if}
              </div>
              <div class="wp-name">{$t(wp.nameKey)}</div>
              <div class="wp-sub">{wp.subtitleKey ? $t(wp.subtitleKey) : wp.subtitle}</div>
            </button>
          {/each}
        </div>

        <div class="panel-title sub-title">{$t('ap2.yourImages')}</div>
        <div class="wp-grid">
          <button
            class="wp-card upload"
            class:dragging
            disabled={sending}
            on:click={() => fileInput.click()}
            on:dragover|preventDefault={() => (dragging = true)}
            on:dragleave={() => (dragging = false)}
            on:drop|preventDefault={(e) => { dragging = false; send(e.dataTransfer.files[0]); }}
          >
            <div class="wp-thumb upload-thumb"><ImagePlus size={22} /></div>
            <div class="wp-name">{$t('ap2.uploadImage')}</div>
            <div class="wp-sub">{$t('ap2.clickOrDrag')}</div>
          </button>
          {#each sent as wp (wp.id)}
            <div class="wp-item">
              <button
                class="wp-card"
                class:selected={$themeState.wallpaperId === UPLOAD_PREFIX + wp.id}
                on:click={() => setWallpaper(UPLOAD_PREFIX + wp.id)}
              >
                <div class="wp-thumb" style="background-image: url({wp.url})">
                  {#if $themeState.wallpaperId === UPLOAD_PREFIX + wp.id}
                    <span class="wp-check"><Check size={14} /></span>
                  {/if}
                </div>
                <div class="wp-name ellipsis">{wp.name}</div>
              </button>
              <button class="vl-btn vl-btn-sm" class:vl-btn-danger={removing === wp.id} aria-label={$t('ap2.removeImage').replace('{name}', wp.name)} on:click={() => removeImage(wp.id)}>
                <Trash2 size={14} /> {removing === wp.id ? $t('ap2.confirm') : $t('ap2.remove')}
              </button>
            </div>
          {/each}
        </div>
        <input bind:this={fileInput} class="file" type="file" accept="image/*" aria-label={$t('ap2.chooseBackground')} on:change={(e) => send(e.currentTarget.files[0])} />
        {#if sending}<Loading text={$t('ap2.uploadingImage')} />{/if}
        {#if uploadError}<p class="note error" role="alert">{uploadError}</p>{/if}
        <p class="note">{$t('ap2.imagesNote')}</p>
      </div>
    </div>

    <div class="right-col">
      <div class="panel vl-glass">
        <div class="panel-title"><Sparkles size={16} /> {$t('ap2.effects')}</div>
        <div class="slider-group">
          <div class="slider-head">
            <span>{$t('ap2.blur')}</span>
            <strong>{$themeState.blur} px</strong>
          </div>
          <input
            type="range"
            min="0"
            max="24"
            bind:value={$themeState.blur}
          />
        </div>
        <div class="slider-group">
          <div class="slider-head">
            <span>{$t('ap2.transparency')}</span>
            <strong>{100 - $themeState.transparency}%</strong>
          </div>
          <input
            type="range"
            min="5"
            max="65"
            value={100 - $themeState.transparency}
            on:input={(e) => themeState.update((s) => ({ ...s, transparency: 100 - Number(e.currentTarget.value) }))}
            aria-label={$t('ap2.transparencyAria')}
          />
          <p class="note">{$t('ap2.transparencyNote')}</p>
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title"><LayoutDashboard size={16} /> {$t('layout.title')}</div>
        <div class="theme-grid">
          <button
            class="theme-opt"
            class:selected={($themeState.shell ?? 'redesenho') === 'redesenho'}
            aria-pressed={($themeState.shell ?? 'redesenho') === 'redesenho'}
            on:click={() => setShell('redesenho')}
          >
            <LayoutGrid size={18} />
            <div>
              <strong>{$t('layout.redesenho')}</strong>
              <span>{$t('layout.redesenhoHint')}</span>
            </div>
          </button>
          <button
            class="theme-opt"
            class:selected={$themeState.shell === 'atual'}
            aria-pressed={$themeState.shell === 'atual'}
            on:click={() => setShell('atual')}
          >
            <LayoutDashboard size={18} />
            <div>
              <strong>{$t('layout.current')}</strong>
              <span>{$t('layout.currentHint')}</span>
            </div>
          </button>
          <button
            class="theme-opt"
            class:selected={$themeState.shell === 'modulos'}
            aria-pressed={$themeState.shell === 'modulos'}
            on:click={() => setShell('modulos')}
          >
            <LayoutGrid size={18} />
            <div>
              <strong>{$t('layout.modules')}</strong>
              <span>{$t('layout.modulesHint')}</span>
            </div>
          </button>
        </div>
        <p class="note">{$t('layout.note')}</p>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title">{$t('ap2.theme')}</div>
        <div class="theme-grid">
          <button
            class="theme-opt"
            class:selected={$themeState.mode === 'light'}
            on:click={() => setMode('light')}
          >
            <Sun size={18} />
            <div>
              <strong>{$t('ap2.light')}</strong>
              <span>{$t('ap2.lightHint')}</span>
            </div>
          </button>
          <button
            class="theme-opt"
            class:selected={$themeState.mode === 'dark'}
            on:click={() => setMode('dark')}
          >
            <Moon size={18} />
            <div>
              <strong>{$t('ap2.dark')}</strong>
              <span>{$t('ap2.darkHint')}</span>
            </div>
          </button>
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title">{$t('ap2.appIcons')}</div>
        <div class="theme-grid">
          <button class="theme-opt" class:selected={$themeState.iconStyle === 'square'} on:click={() => setIconStyle('square')}>
            <span class="icon-sample square">A</span>
            <div>
              <strong>{$t('ap2.iconSquare')}</strong>
              <span>{$t('ap2.iconSquareHint')}</span>
            </div>
          </button>
          <button class="theme-opt" class:selected={$themeState.iconStyle === 'round'} on:click={() => setIconStyle('round')}>
            <span class="icon-sample round">A</span>
            <div>
              <strong>{$t('ap2.iconDiscreet')}</strong>
              <span>{$t('ap2.iconDiscreetHint')}</span>
            </div>
          </button>
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title">{$t('ap2.accentColor')}</div>
        <div class="accent-row">
          {#each ACCENT_COLORS as color}
            <button
              class="accent-btn"
              class:selected={$themeState.accent === color.hex}
              on:click={() => setAccent(color.hex)}
            >
              <span class="swatch" style="background: {color.hex}"></span>
              <span class="c-name">{$t(color.nameKey)}</span>
            </button>
          {/each}
          <label class="accent-btn" class:selected={!isPreset(ACCENT_COLORS, $themeState.accent)}>
            <input class="swatch" type="color" value={$themeState.accent} on:input={(e) => setAccent(e.currentTarget.value)} aria-label={$t('ap2.otherAccent')} />
            <span class="c-name">{$t('ap2.other')}</span>
          </label>
        </div>
        {#if adjusted.accent}
          <p class="note">{$t('ap2.accentAdjusted').split('{color}')[0]}<span class="used-color" style="background: {adjusted.accent.to}"></span> {adjusted.accent.to}{$t('ap2.accentAdjusted').split('{color}')[1]}</p>
        {/if}
      </div>

      <div class="panel vl-glass">
        <div class="panel-title"><Type size={16} /> {$t('ap2.fontColor')}</div>
        <div class="accent-row">
          {#each TEXT_COLORS as color}
            <button
              class="accent-btn"
              class:selected={$themeState.textColor === color.hex}
              on:click={() => setTextColor(color.hex)}
            >
              <span class="swatch" class:auto={!color.hex} style={color.hex ? `background: ${color.hex}` : ''}></span>
              <span class="c-name">{$t(color.nameKey)}</span>
            </button>
          {/each}
          <label class="accent-btn" class:selected={!isPreset(TEXT_COLORS, $themeState.textColor)}>
            <input class="swatch" type="color" value={$themeState.textColor || $resolvedTheme.vars['--vl-text']} on:input={(e) => setTextColor(e.currentTarget.value)} aria-label={$t('ap2.otherFont')} />
            <span class="c-name">{$t('ap2.other')}</span>
          </label>
        </div>
        {#if adjusted.text}
          <p class="note">{$t('ap2.textAdjusted').split('{color}')[0]}<span class="used-color" style="background: {adjusted.text.to}"></span> {adjusted.text.to}{$t('ap2.textAdjusted').split('{color}')[1]}</p>
        {/if}
      </div>

      <div class="panel vl-glass">
        <div class="panel-title"><Eye size={16} /> {$t('ap2.readability')}</div>
        <p class="note">{$t('ap2.readabilityNote')}</p>
        <dl class="ratios">
          <div><dt>{$t('ap2.text')}</dt><dd>{ratio(ratios.text)}</dd></div>
          <div><dt class="muted">{$t('ap2.secondaryText')}</dt><dd>{ratio(ratios.muted)}</dd></div>
          <div><dt class="accent">{$t('ap2.accent')}</dt><dd>{ratio(ratios.accent)}</dd></div>
        </dl>
        {#if $resolvedTheme.veilRaised}
          <p class="note">{$t($themeState.mode === 'dark' ? 'ap2.veilLightDark' : 'ap2.veilDarkLight').replace('{percent}', Math.round($resolvedTheme.veil * 100))}</p>
        {/if}
      </div>
    </div>
  </div>
</section>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .page-head h1 {
    margin: 0;
    font-size: 24px;
  }

  .page-head p {
    margin: 4px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .appearance-grid {
    display: grid;
    grid-template-columns: 1.2fr 1fr;
    gap: 16px;
  }

  .right-col {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .panel {
    padding: 18px;
    border-radius: 10px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .panel-title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 600;
    font-size: 15px;
  }

  .wp-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .wp-card {
    background: transparent;
    border: 2px solid transparent;
    border-radius: 10px;
    padding: 6px;
    text-align: left;
    cursor: pointer;
    color: var(--vl-text);
  }

  .wp-card.selected {
    border-color: var(--vl-accent);
    background: var(--vl-accent-soft);
  }

  .sub-title { margin-top: 4px; }
  .wp-item { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .wp-item .vl-btn { align-self: flex-start; margin-left: 6px; }
  .wp-item .wp-card { width: 100%; }
  .ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .upload { border: 2px dashed var(--vl-border-strong); align-self: start; }
  .upload:hover, .upload.dragging { border-color: var(--vl-accent); background: var(--vl-accent-soft); }
  .upload-thumb { display: grid; place-items: center; color: var(--vl-accent-text); }
  .file { display: none; }
  .note.error { color: var(--vl-red); }

  .wp-thumb {
    height: 74px;
    border-radius: 8px;
    background-size: cover;
    background-position: center;
    position: relative;
    margin-bottom: 6px;
  }

  .wp-check {
    position: absolute;
    top: 6px;
    right: 6px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .wp-name {
    font-size: 13px;
    font-weight: 600;
  }

  .wp-sub {
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .slider-group {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .slider-head {
    display: flex;
    justify-content: space-between;
    font-size: 13px;
  }

  input[type='range'] {
    width: 100%;
    accent-color: var(--vl-accent);
  }

  .theme-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }

  .theme-opt {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px;
    border-radius: 10px;
    border: 1px solid var(--vl-border);
    background: var(--vl-inset);
    color: var(--vl-text);
    text-align: left;
    cursor: pointer;
  }

  .theme-opt.selected {
    border-color: var(--vl-accent);
    background: var(--vl-accent-soft);
  }

  .theme-opt strong {
    display: block;
    font-size: 13px;
  }

  .theme-opt span {
    font-size: 11px;
    color: var(--vl-text-muted);
  }

  .accent-row {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }

  .accent-btn {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    padding: 8px 10px;
    border-radius: 10px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--vl-text);
    cursor: pointer;
  }

  .accent-btn.selected {
    border-color: var(--vl-accent);
    background: var(--vl-accent-soft);
  }

  .swatch {
    width: 28px;
    height: 28px;
    border-radius: 50%;
  }

  input.swatch {
    padding: 0;
    border: 1px solid var(--vl-border-strong);
    background: none;
    cursor: pointer;
    overflow: hidden;
  }

  input.swatch::-webkit-color-swatch-wrapper { padding: 0; }
  input.swatch::-webkit-color-swatch { border: 0; }

  .swatch.auto {
    background: linear-gradient(135deg, #f3f4f6 50%, #111827 50%);
    border: 1px solid var(--vl-border-strong);
  }

  .note {
    margin: 0;
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .used-color {
    display: inline-block;
    width: 12px;
    height: 12px;
    border-radius: 4px;
    border: 1px solid var(--vl-border-strong);
    vertical-align: -2px;
  }

  .ratios {
    margin: 0;
    display: grid;
    gap: 6px;
    font-size: 13px;
  }

  .ratios div { display: flex; justify-content: space-between; }
  .ratios dd { margin: 0; font-variant-numeric: tabular-nums; }
  .ratios .muted { color: var(--vl-text-muted); }
  .ratios .accent { color: var(--vl-accent-text); }

  .c-name {
    font-size: 12px;
  }

  @media (max-width: 1050px) {
    .appearance-grid { grid-template-columns: 1fr; }
    .wp-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .appearance-grid { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .wp-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .icon-sample { display: grid; place-items: center; flex: none; width: 40px; height: 40px; font-weight: 700; color: var(--vl-accent-text); background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); border: 1px solid var(--vl-border); }
  .icon-sample.square { border-radius: 10px; }
  .icon-sample.round { border-radius: 50%; width: 32px; height: 32px; opacity: 0.6; }

  .left-col { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; min-width: 0; }
  .preview { padding: 16px; }
  .preview-head { display: flex; align-items: center; justify-content: space-between; }
  .preview-head .ttl { display: inline-flex; align-items: center; gap: 8px; }
  .live { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--vl-text-muted); border: 1px solid var(--vl-border); border-radius: 999px; padding: 2px 8px; }
  .preview-stage { position: relative; border-radius: 10px; overflow: hidden; min-height: 240px; aspect-ratio: 16 / 9; background: linear-gradient(135deg, #27272a, #18181b) center / cover; }
  .preview-veil { position: absolute; inset: 0; background: var(--vl-veil); backdrop-filter: blur(var(--blur, 0px)); }
  .preview-content { position: relative; height: 100%; display: flex; flex-direction: column; justify-content: space-between; gap: 12px; padding: 14px; color: var(--vl-text); }
  .preview-clock { text-align: center; display: grid; gap: 2px; }
  .preview-clock strong { font-size: 28px; font-weight: 700; line-height: 1; }
  .preview-clock span { font-size: 12px; opacity: 0.85; }
  .preview-tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
  .preview-tile { background: var(--vl-surface); border-radius: 10px; padding: 8px; color: var(--vl-text); display: grid; gap: 2px; min-width: 0; }
  .preview-tile span { font-size: 11px; color: var(--vl-text-muted); overflow-wrap: break-word; }
  .preview-tile strong { font-size: 18px; }
  .preview-apps { display: flex; gap: 6px; justify-content: center; flex-wrap: wrap; }
  .preview-app { background: var(--vl-surface); color: var(--vl-text); border-radius: 8px; padding: 4px 8px; font-size: 12px; }
</style>
