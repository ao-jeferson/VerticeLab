import test from 'node:test'; import assert from 'node:assert/strict';
import { normalizeBoards, activeBoardOf, suggestIntegration, parseParams } from './home-boards.js';
test('quadros padrão e ativo', () => { assert.equal(normalizeBoards([])[0].id, 'casa'); assert.equal(activeBoardOf({ boards: [{ id: 'midia', name: 'Mídia' }], activeBoard: 'x' }), 'midia'); });
test('descoberta Docker sugere integração', () => { assert.equal(suggestIntegration({ id: 'jellyfin', name: 'Jellyfin' }), 'jellyfin'); assert.equal(suggestIntegration({ id: 'wiki' }), null); });
test('parâmetros chave=valor', () => assert.deepEqual(parseParams('a=1\nlixo\nb = 2'), { a: '1', b: '2' }));
