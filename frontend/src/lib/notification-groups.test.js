import { test } from 'node:test';
import assert from 'node:assert/strict';
import { groupNotifications, notificationOrigin, notificationTarget } from './notification-groups.js';

const login = (id, time, user = 'jef') => ({
  id, type: 'auth', action: 'auth', detail: `login de ${user} (10.200.1.4)`,
  text: `auth: login de ${user} (10.200.1.4)`, time,
});

test('repetição do mesmo assunto vira um grupo com contagem e primeira/última', () => {
  const groups = groupNotifications([
    login('1', '2026-12-30T18:11'), login('2', '2026-12-30T15:53'), login('3', '2026-12-30T09:24'),
  ]);
  assert.equal(groups.length, 1);
  assert.equal(groups[0].count, 3);
  assert.equal(groups[0].first, '2026-12-30T09:24');
  assert.equal(groups[0].latest, '2026-12-30T18:11');
  assert.deepEqual(groups[0].items.map((i) => i.id), ['1', '2', '3']);
});

test('usuário diferente é outro assunto, mesmo com o mesmo texto de login falhado', () => {
  const groups = groupNotifications([
    { id: '1', type: 'erro', action: 'auth', detail: "login falhou para 'jef' de 10.200.1.4", text: "auth: login falhou para 'jef' de 10.200.1.4", time: '2026-12-30T09:24' },
    { id: '2', type: 'erro', action: 'auth', detail: "login falhou para 'ao.jeferson@outlook.com' de 10.200.1.4", text: "auth: login falhou para 'ao.jeferson@outlook.com' de 10.200.1.4", time: '2026-12-30T15:51' },
  ]);
  assert.equal(groups.length, 2);
});

test('origem extrai app, usuário e IP do texto', () => {
  assert.deepEqual(notificationOrigin(login('1', '2026-12-30T18:11')), { app: '', user: 'jef', ip: '10.200.1.4' });
  assert.equal(notificationOrigin({ text: 'app: booklore parado por jef', action: 'app', detail: 'booklore parado por jef' }).app, 'booklore');
  assert.equal(notificationOrigin({ text: 'booklore: parado', app: 'booklore' }).app, 'booklore');
});

test('atalho leva para onde resolver: app com log, segurança, GitOps, backup', () => {
  assert.deepEqual(
    notificationTarget({ type: 'erro', kind: 'app', level: 'alerta', app: 'booklore', text: 'booklore: parado' }),
    { labelKey: 'notif.targetAppLog', labelName: 'booklore', app: 'booklore', tab: 'logs' },
  );
  assert.equal(notificationTarget(login('1', '2026-12-30T18:11')).section, 'usuarios');
  assert.equal(notificationTarget({ type: 'info', action: 'publicar', detail: 'draw-io enviado ao Git e ao Komodo', text: 'publicar: draw-io enviado ao Git e ao Komodo' }).route, 'gitops');
  assert.equal(notificationTarget({ type: 'erro', kind: 'backup', level: 'alerta', text: 'backup falhou' }).section, 'backup');
  assert.equal(notificationTarget({ type: 'info', action: 'app', detail: 'Nginx reiniciado', text: 'app: Nginx reiniciado' }).app, 'Nginx');
});
