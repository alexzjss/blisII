import { readFile, writeFile } from 'node:fs/promises';

const read = path => readFile(new URL(path, import.meta.url), 'utf8');
const asset = async (path, type) => `data:${type};base64,${(await readFile(new URL(path, import.meta.url))).toString('base64')}`;
const [index, data, app, styles, logo, favicon, font, fontLicense] = await Promise.all([
  read('index.html'), read('data.js'), read('app.js'), read('styles.css'),
  asset('klaus-symbol.svg', 'image/svg+xml'),
  asset('favicon.svg', 'image/svg+xml'),
  asset('node_modules/@fontsource-variable/sora/files/sora-latin-wght-normal.woff2', 'font/woff2'),
  read('SORA-OFL.txt')
]);
const code = `${data.replace(/^export /gm, '')}\n${app.replace(/^import .* from '\.\/data\.js';\r?\n/, '')}`
  .replaceAll('/klaus-symbol.svg', logo)
  .replace(/<\/script/gi, '<\\/script');
const css = styles.replaceAll('/fonts/sora-latin-wght-normal.woff2', font);
const html = index
  .replace(/^\s*<link rel="preload"[^\n]+\r?\n/m, '')
  .replace('href="/favicon.svg"', `href="${favicon}"`)
  .replace('<link rel="stylesheet" href="/styles.css">', () => `<style>\n${css}\n</style>`)
  .replace('<script type="module" src="/app.js"></script>', () => `<script type="text/plain" id="sora-font-license">\n${fontLicense.replace(/<\/script/gi, '<\\/script')}\n</script>\n<script type="module">\n${code}\n</script>`);
if (html.includes('src="/app.js"') || html.includes('href="/styles.css"')) throw new Error('Incomplete standalone build');
const output = new URL('../Klaus-Plataforma-Final.html', import.meta.url);
await writeFile(output, html, 'utf8');
console.log(`Arquivo final: ${output.pathname}\nTamanho: ${Buffer.byteLength(html)} bytes`);
