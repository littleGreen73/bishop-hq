'use strict';
/* Meta → tareas: «Desglosar» en Áreas deja la propuesta en Decidir; solo se crean las tareas marcadas, como se dejen. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores, modeloCon, marcar } = require('./servidor_ayuda.js');

const conObjetivos = () => modeloCon(m => {
  const s = m.areas.find(a => a.id === 'salud');
  s.largo = 'Llegar a los 60 con fuerza';
  s.objetivos = [{ texto: 'Kilómetros corriendo', actual: 120, meta: 800, unidad: 'km' }];
});

test('desglosar un objetivo, editar y crear solo las marcadas', async () => {
  const a = await abrir({ modelo: conObjetivos() });
  a.ir('areas');
  a.click('[data-desglosar="salud:0"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/desglosar', 'POST')[0].cuerpo, { area: 'salud', local: true, objetivo: 0 });
  assert.match(toast(a), /3 tareas propuestas en Decidir/);
  a.ir('decidir');
  const card = a.$('[data-desg="d-1"]');
  assert.match(card.textContent, /Correr una media maratón/);
  marcar(a, a.$('#dk-d-1-1'), false);                                 // desmarca «Hacer el plan»
  a.escribir('#dt-d-1-0', 'Elegir la carrera de otoño');
  a.click('[data-desg-ok="d-1"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/desglose/aprobar', 'POST')[0].cuerpo, { id: 'd-1', tareas: [
    { texto: 'Elegir la carrera de otoño', fecha: '2026-11-04', minutos: 15, energia: 'baja' },
    { texto: 'Comprar zapatillas', fecha: '2026-11-09', minutos: 60, energia: 'media' }] });
  assert.match(toast(a), /2 tareas creadas · plan guardado/);
  assert.ok(!a.$('[data-desg]'));
  assert.deepEqual(sinErrores(a), []);
});

test('el largo plazo con la cadena de IA, y descartar', async () => {
  const a = await abrir({ modelo: conObjetivos() });
  a.ir('areas');
  marcar(a, a.$('#descad'), true);
  a.click('[data-desglosar="salud:"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/desglosar', 'POST')[0].cuerpo, { area: 'salud', local: false });
  a.ir('decidir');
  a.click('[data-desg-no="d-1"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/desglose/descartar', 'POST')[0].cuerpo, { id: 'd-1' });
  assert.ok(!a.$('[data-desg]'));
});
