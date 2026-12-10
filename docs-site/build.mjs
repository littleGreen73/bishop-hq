// Prepara la fuente de la web de documentación (GitHub Pages) sin duplicar las guías:
// copia docs-site/ (portada, diseño, configuración), las guías del repositorio con su front matter
// y el panel (index.html), que sin servidor funciona con datos de ejemplo. Jekyll construye después el HTML.
// Uso: node docs-site/build.mjs [carpeta-destino]   (por defecto _site-src/)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

// Guías publicadas. Una guía nueva solo aparece en la web si se añade aquí.
export const GUIDES = [
  'README.md',
  'GUIA-PILOTO.md',
  'TRASPASO.md',
  'docs/ESQUEMA.md',
  'docs/MIGRACION.md',
];

export const PANEL = 'index.html';

export function titleOf(markdown, fallback) {
  const line = markdown.split(/\r?\n/).find(l => /^#\s+\S/.test(l));
  return line ? line.replace(/^#\s+/, '').trim() : fallback;
}

// Front matter + contenido protegido de Liquid: lo que parezca {{ }} o {% %} en una guía se publica tal cual.
export function wrapGuide(markdown, sourcePath) {
  const body = markdown.replace(/^\uFEFF/, '').replace(/\r\n/g, '\n');
  if (body.includes('{% endraw %}')) throw new Error(`${sourcePath}: contiene {% endraw %} y no se puede proteger`);
  const title = titleOf(body, path.basename(sourcePath, '.md'));
  return [
    '---',
    `title: ${JSON.stringify(title)}`,
    `source_path: ${JSON.stringify(sourcePath)}`,
    '---',
    '{% raw %}',
    body.trimEnd(),
    '{% endraw %}',
    '',
  ].join('\n');
}

function copyDir(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    const a = path.join(from, entry.name), b = path.join(to, entry.name);
    if (entry.isDirectory()) copyDir(a, b);
    else if (entry.name !== 'build.mjs' && !entry.name.endsWith('.test.js')) fs.copyFileSync(a, b);
  }
}

export function build(out = path.join(ROOT, '_site-src'), root = ROOT) {
  out = path.resolve(out);
  if (out === path.resolve(root)) throw new Error('El destino no puede ser la raíz del repositorio');
  fs.rmSync(out, { recursive: true, force: true });
  copyDir(path.join(root, 'docs-site'), out);
  for (const guide of GUIDES) {
    const dest = path.join(out, guide);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, wrapGuide(fs.readFileSync(path.join(root, guide), 'utf8'), guide));
  }
  // El panel se publica tal cual: sin servidor detrás usa sus datos de ejemplo y lo avisa.
  // Front matter vacío no: así Jekyll lo copia sin procesar Liquid ni aplicarle el diseño.
  const panel = path.join(out, 'panel');
  fs.mkdirSync(panel, { recursive: true });
  fs.copyFileSync(path.join(root, PANEL), path.join(panel, 'index.html'));
  return out;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = build(process.argv[2] ? path.resolve(process.argv[2]) : undefined);
  console.log(`Fuente de la web lista en ${path.relative(process.cwd(), out) || '.'}`);
}
