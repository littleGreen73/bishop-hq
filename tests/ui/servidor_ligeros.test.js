'use strict';
/* Proyectos sin bóveda: crear, editar, borrar con dos pulsaciones y pasar a bóveda. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('crear un proyecto sin bóveda abre su ficha editable y guarda los cambios', async () => {
  const a = await abrir();
  a.ir('proyectos');
  a.escribir('#nbv', 'Reforma del baño');
  a.cambiar('#nbar', 'personal');
  a.click('[data-act="crear-ligero"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/proyecto/nuevo', 'POST')[0].cuerpo, { nombre: 'Reforma del baño', area: 'personal' });
  assert.match(toast(a), /creado sin bóveda/);
  const f = a.$('[data-ligform]');
  assert.ok(f);
  a.cambiar('#lgf', 'En marcha');
  a.escribir('#lgw', '30');
  a.escribir('#lgs', 'Pedir presupuesto');
  a.escribir('#lgt', 'Medir\n\nElegir azulejos');
  a.enviar(`[data-ligform="${f.dataset.ligform}"]`);
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/proyecto/editar', 'POST')[0].cuerpo,
    { id: f.dataset.ligform, fase: 'En marcha', avance: 30, repo: '', sig: 'Pedir presupuesto', tareas: ['Medir', 'Elegir azulejos'], nota: '' });
  assert.match(toast(a), /Proyecto guardado/);
  assert.deepEqual(sinErrores(a), []);
});

test('pasar a bóveda y borrar con dos pulsaciones', async () => {
  const a = await abrir();
  a.ir('proyectos');
  a.escribir('#nbv', 'Huerto');
  a.click('[data-act="crear-ligero"]');
  await a.asentar();
  a.click('[data-act="lig-borrar"]');
  assert.equal(a.servidor.de('/api/proyecto/borrar', 'POST').length, 0);
  assert.match(a.$('[data-act="lig-borrar"]').textContent, /Pulsa otra vez/);
  a.click('[data-act="lig-boveda"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/proyecto/a-boveda', 'POST').length, 1);
  assert.match(toast(a), /bóveda Huerto-vault/);
  assert.equal(a.$('[data-ligform]'), null);
});
