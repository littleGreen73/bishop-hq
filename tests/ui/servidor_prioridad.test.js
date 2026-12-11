'use strict';
/* Prioridad 1/2/3 (método NorthPlanner): círculo en cada tarea, cambiarla en las propias, crearla con prioridad y «¿Qué hago ahora?». */
const test = require('node:test');
const assert = require('node:assert/strict');
const { abrir, toast, sinErrores, modeloCon } = require('./servidor_ayuda.js');

const conPrioridades = () => modeloCon(m => {
  m.tareas.filter(t => (t.col === 'h' || t.col === 'v') && !t.ro).forEach(t => { t.pri = 2; });
  const hoy = m.tareas.filter(t => t.col === 'h' && !t.ro && !t.hecha && !(m.hechas_hoy || []).includes(t.id));
  hoy[hoy.length - 1].pri = 1;
  m.tareas.push({ id: 'u-mia', x: 'Mía', p: 'BISHOP', d: 'hoy', col: 'h', ar: 'personal', min: 25, voz: false, due: m.hoy, hecha: false, propia: true, pri: 3 });
});

test('cada tarea enseña su prioridad y una propia se cambia con un clic', async () => {
  const a = await abrir({ modelo: conPrioridades() });
  a.ir('tareas');
  assert.ok(a.$$('.prio').length > 0);
  assert.equal(a.$('[data-pri="u-mia"]').textContent, '3');
  a.click('[data-pri="u-mia"]');
  await a.asentar();
  assert.deepEqual(a.servidor.de('/api/tarea/prioridad', 'POST')[0].cuerpo, { id: 'u-mia', prioridad: 1 });
  assert.match(toast(a), /Prioridad 1: Crítica/);
  assert.equal(a.$('[data-pri="u-mia"]').textContent, '1');
  assert.deepEqual(sinErrores(a), []);
});

test('«¿Qué hago ahora?» propone antes una de prioridad 1', async () => {
  const a = await abrir({ modelo: conPrioridades() });
  assert.equal(a.eval('siguiente().pri'), 1);
  assert.match(a.eval('motivo(siguiente())'), /^Es de prioridad 1\./);
});

test('una tarea nueva lleva la prioridad elegida', async () => {
  const a = await abrir();
  a.ir('tareas');
  a.escribir('#tn', 'Llamar al banco');
  a.$('#tpri').value = '1';
  a.enviar('#ntform');
  await a.asentar();
  assert.equal(a.servidor.de('/api/tarea/nueva', 'POST')[0].cuerpo.prioridad, 1);
});
