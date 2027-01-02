// Stacks integradas sugeridas: apps que costumam ser usados juntos. A origem é o repositório ou a
// discussão onde a combinação aparece. Cada app passa pela mesma conferência da Loja ao instalar.
export const INTEGRATED_STACKS = [
  {
    id: 'arr', nameKey: 'st.stack.arr.name', summaryKey: 'st.stack.arr.summary',
    name: 'Arr: busca e downloads de filmes e séries',
    summary: 'Indexadores, cliente de download e os gerenciadores de filmes, séries e legendas.',
    apps: ['prowlarr', 'qbittorrent', 'sonarr', 'radarr', 'bazarr', 'jellyseerr'],
    sources: [
      { label: 'RichDaMan/arr-stack (GitHub)', url: 'https://github.com/RichDaMan/arr-stack' },
      { label: 'Ravencentric/awesome-arr (GitHub)', url: 'https://github.com/Ravencentric/awesome-arr' },
      { labelKey: 'st.stack.arr.source', label: 'r/selfhosted: compose NAS com Sonarr e Radarr (Reddit)', url: 'https://redlib.hackliberty.org/r/selfhosted/comments/113ubmn/docker_compose_nas_featuring_sonarr_radarr' },
    ],
  },
  {
    id: 'midia-jellyfin', nameKey: 'st.stack.jellyfin.name', summaryKey: 'st.stack.jellyfin.summary',
    name: 'Jellyfin com pedidos',
    summary: 'Servidor de mídia com um painel para as pessoas pedirem filmes e séries.',
    apps: ['jellyfin', 'jellyseerr'],
    sources: [
      { label: 'Schaka/media-server-guide (GitHub)', url: 'https://github.com/Schaka/media-server-guide' },
      { label: 'navilg/media-stack (GitHub)', url: 'https://github.com/navilg/media-stack' },
    ],
  },
  {
    id: 'monitoramento', nameKey: 'st.stack.monitoring.name', summaryKey: 'st.stack.monitoring.summary',
    name: 'Monitoramento do servidor',
    summary: 'Painel de status, métricas e logs dos containers.',
    apps: ['uptime-kuma', 'beszel', 'dozzle', 'prometheus', 'grafana'],
    sources: [
      { labelKey: 'st.stack.monitoring.source', label: 'armdev/awesome-docker-compose (GitHub, lista de composes)', url: 'https://github.com/armdev/awesome-docker-compose' },
    ],
  },
  {
    id: 'automacao-casa', nameKey: 'st.stack.home.name', summaryKey: 'st.stack.home.summary',
    name: 'Automação residencial',
    summary: 'Home Assistant com MQTT e integração Zigbee.',
    apps: ['mosquitto', 'home-assistant', 'node-red', 'zigbee2mqtt'],
    sources: [
      { label: 'blaineventurine/home-automation-docker (GitHub)', url: 'https://github.com/blaineventurine/home-automation-docker' },
    ],
  },
  {
    id: 'painel-homelab', nameKey: 'st.stack.panel.name', summaryKey: 'st.stack.panel.summary',
    name: 'Painel do homelab',
    summary: 'Página inicial com atalhos, status e logs; Portainer só se for usar o socket.',
    apps: ['homepage', 'uptime-kuma', 'dozzle'],
    sources: [
      { label: 'jgwehr/homelab-docker (GitHub)', url: 'https://github.com/jgwehr/homelab-docker' },
    ],
  },
];
