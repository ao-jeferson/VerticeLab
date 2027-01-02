// Códigos de tempo da OMM, que o Open-Meteo devolve, em texto e ícone (ver components/widgets/WeatherIcon.svelte).
import { currentLocale, DEFAULT_LOCALE, DICT } from './i18n.js';
const pt = (key) => DICT[currentLocale()]?.[key] ?? DICT[DEFAULT_LOCALE][key] ?? key;
const CODES = [
  [[0], 'hm.sky.clear', 'clear'],
  [[1], 'hm.sky.partlyFew', 'partly'],
  [[2], 'hm.sky.partly', 'partly'],
  [[3], 'hm.sky.cloud', 'cloud'],
  [[45, 48], 'hm.sky.fog', 'fog'],
  [[51, 53, 55], 'hm.sky.drizzle', 'drizzle'],
  [[56, 57], 'hm.sky.drizzleFreezing', 'drizzle'],
  [[61], 'hm.sky.rainLight', 'rain'],
  [[63], 'hm.sky.rain', 'rain'],
  [[65], 'hm.sky.rainHeavy', 'rain'],
  [[66, 67], 'hm.sky.rainFreezing', 'rain'],
  [[71, 73, 75, 77], 'hm.sky.snow', 'snow'],
  [[80, 81], 'hm.sky.showers', 'rain'],
  [[82], 'hm.sky.showersHeavy', 'rain'],
  [[85, 86], 'hm.sky.snowShowers', 'snow'],
  [[95, 96, 97, 99], 'hm.sky.storm', 'storm'],
];

export function describeWeather(code, isDay = true, tr = pt) {
  const [, labelKey, icon] = CODES.find(([codes]) => codes.includes(code)) ?? [null, 'hm.sky.unknown', 'cloud'];
  return { label: tr(labelKey), icon: !isDay && (icon === 'clear' || icon === 'partly') ? `${icon}-night` : icon };
}

// date vem como AAAA-MM-DD, já no dia da cidade. Meio-dia evita cair no dia anterior pelo fuso.
export function dayLabel(date, index, tr = pt, localeCode = currentLocale()) {
  if (index === 0) return tr('hm.sky.today');
  return new Date(`${date}T12:00:00`).toLocaleDateString(localeCode, { weekday: 'short' }).replace('.', '');
}

export const degrees = (value) => (value == null ? '—' : `${Math.round(value) || 0}°`);
