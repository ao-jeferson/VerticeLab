// Códigos de tempo da OMM, que o Open-Meteo devolve, em texto e ícone (ver components/widgets/WeatherIcon.svelte).
import { currentLocale } from './i18n.js';
const CODES = [
  [[0], 'Céu limpo', 'clear'],
  [[1], 'Poucas nuvens', 'partly'],
  [[2], 'Parcialmente nublado', 'partly'],
  [[3], 'Nublado', 'cloud'],
  [[45, 48], 'Neblina', 'fog'],
  [[51, 53, 55], 'Garoa', 'drizzle'],
  [[56, 57], 'Garoa congelante', 'drizzle'],
  [[61], 'Chuva fraca', 'rain'],
  [[63], 'Chuva', 'rain'],
  [[65], 'Chuva forte', 'rain'],
  [[66, 67], 'Chuva congelante', 'rain'],
  [[71, 73, 75, 77], 'Neve', 'snow'],
  [[80, 81], 'Pancadas de chuva', 'rain'],
  [[82], 'Pancadas fortes', 'rain'],
  [[85, 86], 'Pancadas de neve', 'snow'],
  [[95, 96, 97, 99], 'Trovoadas', 'storm'],
];

export function describeWeather(code, isDay = true) {
  const [, label, icon] = CODES.find(([codes]) => codes.includes(code)) ?? [null, 'Sem descrição', 'cloud'];
  return { label, icon: !isDay && (icon === 'clear' || icon === 'partly') ? `${icon}-night` : icon };
}

// date vem como AAAA-MM-DD, já no dia da cidade. Meio-dia evita cair no dia anterior pelo fuso.
export function dayLabel(date, index) {
  if (index === 0) return 'Hoje';
  return new Date(`${date}T12:00:00`).toLocaleDateString(currentLocale(), { weekday: 'short' }).replace('.', '');
}

export const degrees = (value) => (value == null ? '—' : `${Math.round(value) || 0}°`);
