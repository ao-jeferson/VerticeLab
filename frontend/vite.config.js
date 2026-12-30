import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'

// Gera dist/sw.js a partir de sw.js com a lista real de assets do build:
// cache versionado pelo hash dos nomes, então versão nova nunca mistura
// shell velho com asset novo (nem prende o usuário na versão anterior).
function serviceWorker() {
  return {
    name: 'verticelab-sw',
    apply: 'build',
    generateBundle(_options, bundle) {
      const assets = Object.keys(bundle)
        .filter((name) => !name.endsWith('.map'))
        .map((name) => `/${name}`)
        .sort()
      const precache = [
        '/',
        '/index.html',
        '/manifest.webmanifest',
        '/icon-192.png',
        '/icon-512.png',
        '/icon-maskable-512.png',
        '/apple-touch-icon.png',
        ...assets.filter((name) => name !== '/index.html'),
      ]
      const version = createHash('sha256').update(precache.join('\n')).digest('hex').slice(0, 12)
      const source = readFileSync(new URL('./sw.js', import.meta.url), 'utf8')
        .replaceAll('__VERSION__', version)
        .replaceAll('__PRECACHE__', JSON.stringify([...new Set(precache)], null, 2))
      this.emitFile({ type: 'asset', fileName: 'sw.js', source })
    },
  }
}

export default defineConfig({
  plugins: [svelte(), serviceWorker()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000'
    }
  }
})
