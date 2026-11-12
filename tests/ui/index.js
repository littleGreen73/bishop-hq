'use strict';
// Punto de entrada de `node --test tests/ui`: Node 24 trata esa ruta como un módulo, no como una carpeta,
// así que aquí se cargan todos los ficheros *.test.js de la carpeta.
const fs = require('node:fs');
const path = require('node:path');

for (const f of fs.readdirSync(__dirname).sort()) {
  if (f.endsWith('.test.js')) require(path.join(__dirname, f));
}
