'use strict';
/* Widget «Agentes» en La IA: sesiones de Claude Code y Codex leídas del servidor (solo lectura). */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, sinErrores } = require('./servidor_ayuda.js');

test('La IA enseña las sesiones de los agentes y se puede actualizar', async () => {
  const a = await abrir();
  a.ir('ia');
  await a.asentar();
  const card = () => a.$('.agc');
  assert.equal(a.servidor.de('/api/agentes', 'GET').length, 1);
  assert.match(card().textContent, /1 en marcha/);
  assert.match(card().textContent, /Arregla el test de vencimientos/);
  assert.match(card().textContent, /Claude Code · Bishop-vault · 3 tuyos \/ 4 suyos/);
  assert.match(card().textContent, /Codex · otro/);
  assert.match(card().textContent, /Codex \(no encuentro la carpeta\)/);
  assert.match(card().textContent, /Stop · 1/);
  a.click('[data-act="agentes-recargar"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/agentes', 'GET').length, 2);
  assert.deepEqual(sinErrores(a), []);
});
