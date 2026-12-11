'use strict';
/* Finanzas en solo lectura: el resumen de la hoja sale en la tarjeta de Finanzas de Áreas. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, sinErrores } = require('./servidor_ayuda.js');

test('Áreas enseña el resumen de Finanzas y se puede actualizar', async () => {
  const a = await abrir();
  a.ir('areas');
  await a.asentar();
  const w = () => a.$('.finw');
  assert.equal(a.servidor.de('/api/finanzas', 'GET').length, 1);
  assert.match(w().textContent, /Patrimonio48.250 €/);
  assert.match(w().textContent, /Solo lectura · Google Sheets · leído a las 10:30/);
  a.ir('inicio'); a.ir('areas');
  assert.equal(a.servidor.de('/api/finanzas', 'GET').length, 1);        // no se pide en cada visita
  a.click('[data-act="fin-recargar"]');
  await a.asentar();
  const r = a.servidor.de('/api/finanzas', 'GET');
  assert.equal(r.length, 2);
  assert.deepEqual(sinErrores(a), []);
});
