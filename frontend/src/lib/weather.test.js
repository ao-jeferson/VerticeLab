import test from 'node:test';
import assert from 'node:assert/strict';
import { dayLabel, degrees, describeWeather } from './weather.js';

test('código vira texto e ícone, com versão da noite só para céu aberto', () => {
  assert.deepEqual(describeWeather(0, false), { label: 'Céu limpo', icon: 'clear-night' });
  assert.deepEqual(describeWeather(63, false), { label: 'Chuva', icon: 'rain' });
  assert.equal(describeWeather(1234).label, 'Sem descrição');
});

test('dia e temperatura', () => {
  assert.equal(dayLabel('2026-12-26', 0), 'Hoje');
  assert.equal(dayLabel('2026-12-27', 1), 'dom');
  assert.deepEqual([degrees(24.6), degrees(-0.3), degrees(null)], ['25°', '0°', '—']);
});
