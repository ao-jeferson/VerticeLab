<script>
  import { Cloud, CloudDrizzle, CloudFog, CloudLightning, CloudMoon, CloudRain, CloudSnow, CloudSun, Moon, Sun } from 'lucide-svelte';
  export let icon;
  export let size = 18;
  const ICONS = {
    clear: Sun, 'clear-night': Moon, partly: CloudSun, 'partly-night': CloudMoon, cloud: Cloud, fog: CloudFog,
    drizzle: CloudDrizzle, rain: CloudRain, snow: CloudSnow, storm: CloudLightning,
  };
</script>

<svelte:component this={ICONS[icon]} {size} aria-hidden="true" />
