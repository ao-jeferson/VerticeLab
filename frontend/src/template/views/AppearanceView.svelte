<script>
  import { Sun, Moon, Check, Sparkles, Image as ImageIcon } from 'lucide-svelte';
  import { themeState, ACCENT_COLORS, WALLPAPERS } from '../store.js';

  function setMode(mode) {
    themeState.update((s) => ({ ...s, mode }));
  }

  function setAccent(hex) {
    themeState.update((s) => ({ ...s, accent: hex }));
  }

  function setWallpaper(id) {
    themeState.update((s) => ({ ...s, wallpaperId: id }));
  }
</script>

<section class="page">
  <div class="page-head">
    <div>
      <h1>Aparência e papel de parede</h1>
      <p>Personalize o visual do seu painel, escolha um papel de parede e ajuste os efeitos visuais.</p>
    </div>
  </div>

  <div class="appearance-grid">
    <div class="left-col">
      <div class="panel vl-glass">
        <div class="panel-title"><ImageIcon size={16} /> Papel de parede</div>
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
                  <span class="wp-check"><Check size={12} /></span>
                {/if}
              </div>
              <div class="wp-name">{wp.name}</div>
              <div class="wp-sub">{wp.subtitle}</div>
            </button>
          {/each}
        </div>
      </div>
    </div>

    <div class="right-col">
      <div class="panel vl-glass">
        <div class="panel-title"><Sparkles size={16} /> Efeitos visuais</div>
        <div class="slider-group">
          <div class="slider-head">
            <span>Desfoque do papel de parede</span>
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
            <span>Transparência dos painéis</span>
            <strong>{$themeState.transparency}%</strong>
          </div>
          <input
            type="range"
            min="35"
            max="95"
            bind:value={$themeState.transparency}
          />
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title">Tema</div>
        <div class="theme-grid">
          <button
            class="theme-opt"
            class:selected={$themeState.mode === 'light'}
            on:click={() => setMode('light')}
          >
            <Sun size={18} />
            <div>
              <strong>Claro</strong>
              <span>Ideal para ambientes iluminados</span>
            </div>
          </button>
          <button
            class="theme-opt"
            class:selected={$themeState.mode === 'dark'}
            on:click={() => setMode('dark')}
          >
            <Moon size={18} />
            <div>
              <strong>Escuro</strong>
              <span>Para ambientes com pouca luz</span>
            </div>
          </button>
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-title">Cor de destaque</div>
        <div class="accent-row">
          {#each ACCENT_COLORS as color}
            <button
              class="accent-btn"
              class:selected={$themeState.accent === color.hex}
              on:click={() => setAccent(color.hex)}
            >
              <span class="swatch" style="background: {color.hex}"></span>
              <span class="c-name">{color.name}</span>
            </button>
          {/each}
        </div>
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
    font-size: 22px;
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
    border-radius: 14px;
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
    border-radius: 12px;
    padding: 6px;
    text-align: left;
    cursor: pointer;
    color: var(--vl-text);
  }

  .wp-card.selected {
    border-color: var(--vl-accent);
    background: var(--vl-accent-soft);
  }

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
    color: #fff;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .wp-name {
    font-size: 12.5px;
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
    background: rgba(0, 0, 0, 0.1);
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

  .c-name {
    font-size: 11.5px;
  }

  @media (max-width: 1050px) {
    .appearance-grid { grid-template-columns: 1fr; }
    .wp-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
</style>
