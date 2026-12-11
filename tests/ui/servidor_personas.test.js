'use strict';
/* Personas: añadir, registrar contacto, editar la ficha y borrar con dos pulsaciones. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores } = require('./servidor_ayuda.js');

test('cumpleaños y «toca» arriba; registrar contacto quita el aviso', async () => {
  const a = await abrir();
  a.ir('personas');
  assert.match(a.$('.perav').textContent, /Ana López · hoy/);
  assert.match(a.$('.perav').textContent, /Hace tiempo que no hablas con/);
  a.escribir('#pcn', 'Llamada de seguimiento');
  a.click('[data-act="per-contacto"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/persona/contacto', 'POST')[0].cuerpo, { id: 'p-1', nota: 'Llamada de seguimiento' });
  assert.match(toast(a), /hoy has hablado con Ana López/);
  assert.match(a.$('.perhis').textContent, /Llamada de seguimiento/);
  assert.match(a.$('.perfi h2').textContent, /hablasteis hoy/);
  assert.deepEqual(sinErrores(a), []);
});

test('añadir, editar y borrar', async () => {
  const a = await abrir();
  a.ir('personas');
  a.escribir('#pnn', 'Marta');
  a.cambiar('#pnr', 'empleo');
  a.enviar('#pnform');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/persona/nueva', 'POST')[0].cuerpo, { nombre: 'Marta', relacion: 'empleo' });
  assert.equal(a.$('[data-perform]').dataset.perform, 'p-3');
  a.escribir('#pfc', '14');
  a.escribir('#pfb', '3-15');
  a.enviar('[data-perform="p-3"]');
  await a.asentar();
  assert.equal(a.servidor.de('/api/persona/editar', 'POST').length, 0);
  assert.match(toast(a), /mm-dd/);
  a.escribir('#pfb', '03-15');
  a.escribir('#pfo', 'Recruiter');
  a.enviar('[data-perform="p-3"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/persona/editar', 'POST')[0].cuerpo,
    { id: 'p-3', nombre: 'Marta', relacion: 'empleo', cada: 14, cumple: '03-15', proyecto: '', notas: 'Recruiter' });
  a.click('[data-act="per-borrar"]');
  assert.match(a.$('[data-act="per-borrar"]').textContent, /Pulsa otra vez/);
  a.click('[data-act="per-borrar"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/persona/borrar', 'POST')[0].cuerpo, { id: 'p-3' });
  assert.ok(!a.$$('[data-per]').some(b => /Marta/.test(b.textContent)));
  assert.deepEqual(sinErrores(a), []);
});
