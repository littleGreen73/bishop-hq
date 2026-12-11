'use strict';
/* Objetivos a 12 meses y largo plazo por área, y hábitos «a evitar» (método NorthPlanner), en Áreas. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores, modeloCon, casillaHabito } = require('./servidor_ayuda.js');

const conObjetivos = () => modeloCon(m => {
  const s = m.areas.find(a => a.id === 'salud');
  s.largo = 'Llegar a los 60 con fuerza';
  s.objetivos = [{ texto: 'Entrenos en el año', actual: 142, meta: 180, unidad: 'días' }];
  m.habitos.push({ id: 7, n: 'Picar entre horas', ar: 'salud', racha: 6, hoy: false, mes: 24, tipo: 'evitar' });
});

test('se ven el largo plazo, la barra del objetivo y el hábito a evitar', async () => {
  const a = await abrir({ modelo: conObjetivos() });
  a.ir('areas');
  const t = a.$('#app').textContent;
  assert.match(t, /Largo plazo Llegar a los 60 con fuerza/);
  assert.match(t, /Entrenos en el año142 \/ 180 días/);
  assert.equal(a.$('[data-obj-fila] [role="progressbar"]').getAttribute('aria-valuenow'), '79');
  assert.match(casillaHabito(a, 7).closest('.hab').textContent, /evitar.*Picar entre horas.*6 días sin/);
  assert.deepEqual(sinErrores(a), []);
});

test('+1 suma al objetivo y editar manda la lista completa', async () => {
  const a = await abrir({ modelo: conObjetivos() });
  a.ir('areas');
  a.click('[data-objmas="salud:0"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/area/objetivo', 'POST')[0].cuerpo, { area: 'salud', i: 0, actual: 143 });
  a.click('[data-objedit="salud"]');
  a.escribir('#ot1', 'Media maratón');
  a.escribir('#om1', '1');
  a.enviar('[data-objform="salud"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/area/objetivos', 'POST')[0].cuerpo, {
    area: 'salud', largo: 'Llegar a los 60 con fuerza',
    objetivos: [{ texto: 'Entrenos en el año', actual: 143, meta: 180, unidad: 'días' }, { texto: 'Media maratón', actual: 0, meta: 1, unidad: '' }]
  });
  assert.match(toast(a), /Objetivos guardados/);
  assert.equal(a.$$('[data-obj-fila]').length, 2);
});

test('añadir un hábito a evitar y borrarlo con dos pulsaciones', async () => {
  const a = await abrir();
  a.ir('areas');
  a.escribir('#nhn', 'Móvil en la cama');
  a.cambiar('#nhar', 'personal');
  a.cambiar('#nht', 'evitar');
  a.enviar('#nhform');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/habito/nuevo', 'POST')[0].cuerpo, { nombre: 'Móvil en la cama', area: 'personal', tipo: 'evitar' });
  const id = '7';      // el demo trae seis hábitos
  assert.match(casillaHabito(a, id).closest('.hab').textContent, /evitar.*Móvil en la cama/);
  a.click(`[data-habdel="${id}"]`);
  assert.equal(a.servidor.de('/api/habito/borrar', 'POST').length, 0);
  a.click(`[data-habdel="${id}"]`);
  await a.asentar();
  assert.equal(a.servidor.de('/api/habito/borrar', 'POST').length, 1);
  assert.equal(casillaHabito(a, id), null);
  assert.equal(a.$('[data-habdel="1"]'), null, 'el entreno no se puede borrar');
});
