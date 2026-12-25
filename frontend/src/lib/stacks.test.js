import test from 'node:test';
import assert from 'node:assert/strict';
import { PLATFORM_PROJECT, appChoices, countStacks, splitPlatform } from './stacks.js';

test('junta os containers do VerticeLab em uma stack e mantém os apps separados', () => {
  const { stack, others } = splitPlatform([
    { name: 'verticelab-ui', project: 'verticelab', status: 'running' },
    { name: 'jellyfin', project: 'jellyfin', status: 'running' },
    { name: 'verticelab-kopia', project: 'verticelab', status: 'exited' },
  ]);
  assert.deepEqual(stack.containers.map((c) => c.name), ['verticelab-ui', 'verticelab-kopia']);
  assert.equal(stack.running, 1);
  assert.equal(stack.ok, false);
  assert.deepEqual(others.map((c) => c.name), ['jellyfin']);
});

test('sem containers do VerticeLab não há stack', () => {
  assert.equal(splitPlatform([{ name: 'x', project: 'avulso', status: 'running' }]).stack, null);
});

test('a lista de apps abre no primeiro app, não em um container do VerticeLab', () => {
  const ui = { name: 'verticelab-ui', project: 'verticelab' };
  const gitea = { name: 'gitea', project: 'gitea' };
  assert.deepEqual(appChoices([ui, gitea]), { others: [gitea], platform: true, first: 'gitea' });
  assert.equal(appChoices([ui]).first, PLATFORM_PROJECT);
  assert.equal(appChoices([]).first, null);
});

test('o VerticeLab conta como um item', () => {
  assert.equal(countStacks([{ project: 'verticelab' }, { project: 'verticelab' }, { project: 'gitea' }]), 2);
  assert.equal(countStacks([{ project: 'gitea' }]), 1);
});
