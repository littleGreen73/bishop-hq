'use strict';
/* «Poner al día»: un botón en Proyectos que propone en Decidir cómo actualizar el STATUS de cada bóveda. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('poner al día todas las bóvedas deja las propuestas en Decidir', async () => {
  const a = await abrir();
  a.ir('proyectos');
  a.click('[data-act="poner-al-dia"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/poner-al-dia', 'POST').length, 1);
  assert.match(toast(a), /1 propuesta de STATUS en Decidir/);
  const card = a.$('.aldia');
  assert.ok(card);
  assert.match(card.textContent, /propuesta en Decidir/);
  assert.match(card.textContent, /2 chats recogidos/);
  a.click('[data-act="aldia-decidir"]');
  await a.asentar();
  assert.ok(a.$$('.dec').some(d => /Poner al día/.test(d.textContent)));
  assert.deepEqual(sinErrores(a), []);
});
