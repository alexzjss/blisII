import http from 'node:http';
import { readFile } from 'node:fs/promises';
const files = {
  '/': ['index.html', 'text/html'],
  '/index.html': ['index.html', 'text/html'],
  '/app.js': ['app.js', 'text/javascript'],
  '/data.js': ['data.js', 'text/javascript'],
  '/styles.css': ['styles.css', 'text/css'],
  '/favicon.svg': ['favicon.svg', 'image/svg+xml'],
  '/klaus-symbol.svg': ['klaus-symbol.svg', 'image/svg+xml'],
  '/fonts/sora-latin-wght-normal.woff2': ['node_modules/@fontsource-variable/sora/files/sora-latin-wght-normal.woff2', 'font/woff2']
};
const port = Number(process.env.PORT || 4173);
http.createServer(async (req, res) => {
  const entry = files[new URL(req.url, 'http://localhost').pathname];
  if (!entry) { res.writeHead(404); return res.end('Not found'); }
  try {
    const content = await readFile(new URL(entry[0], import.meta.url));
    res.writeHead(200, { 'Content-Type': `${entry[1]}; charset=utf-8`, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
    res.end(content);
  } catch {
    res.writeHead(500); res.end('Unable to serve prototype.');
  }
}).listen(port, '127.0.0.1', () => console.log(`Protótipo CLM: http://127.0.0.1:${port}`));
