'use strict';
/* Vencimientos en Áreas: apuntar, pasar a tarea, renovar y borrar con dos pulsaciones. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('apuntar un vencimiento y gestionarlo desde Áreas', async () => {
  const a = await abrir();
  a.ir('areas');
  const card = () => a.$('.vencc');
  assert.match(card().textContent, /ITV/);
  assert.match(card().textContent, /1 por renovar/);
  a.escribir('#vn', 'Seguro del hogar');
  a.escribir('#vf', '2027-02-01');
  a.cambiar('#vc', 'seguro');
  a.cambiar('#vr', 'anual');
  a.escribir('#vi', '310');
  a.enviar('#vform');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/vencimiento/nuevo', 'POST')[0].cuerpo,
    { nombre: 'Seguro del hogar', fecha: '2027-02-01', categoria: 'seguro', repeticion: 'anual', aviso: 30, importe: 310 });
  assert.match(toast(a), /Apuntado: Seguro del hogar/);
  a.click('[data-act="venc-tarea"][data-vid="v-1"]');
  await a.asentar();
  assert.match(toast(a), /Tarea creada: Renovar: ITV/);
  assert.ok(!a.$('[data-act="venc-tarea"][data-vid="v-1"]'));
  a.click('[data-act="venc-renovar"][data-vid="v-1"]');
  await a.asentar();
  assert.match(toast(a), /ITV: la próxima vez, 20 de noviembre de 2027/);
  a.click('[data-act="venc-borrar"][data-vid="v-1"]');
  assert.equal(a.servidor.de('/api/vencimiento/borrar', 'POST').length, 0);
  assert.match(a.$('[data-act="venc-borrar"][data-vid="v-1"]').textContent, /Pulsa otra vez/);
  a.click('[data-act="venc-borrar"][data-vid="v-1"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/vencimiento/borrar', 'POST')[0].cuerpo, { id: 'v-1' });
  assert.doesNotMatch(card().textContent, /ITV/);
  assert.deepEqual(sinErrores(a), []);
});

test('sin fecha no se envía', async () => {
  const a = await abrir();
  a.ir('areas');
  a.escribir('#vn', 'DNI');
  a.enviar('#vform');
  await a.asentar();
  assert.equal(a.servidor.de('/api/vencimiento/nuevo', 'POST').length, 0);
  assert.match(toast(a), /Pon la fecha/);
});
