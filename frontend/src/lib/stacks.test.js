import test from 'node:test';
import assert from 'node:assert/strict';
import { splitPlatform } from './stacks.js';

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
