// Print FTN (forensicstournament.net) result-sheet pages to PDF, the form the FTN parsers read.
//
//   mkdir bs && (cd bs && npm pack bootstrap@5.3.3 && tar -xzf bootstrap-5.3.3.tgz)
//   node scrapers/ftn_print.js <out dir> <bs/package/dist> <url> "<file name>.pdf" [<url> "<file>.pdf" ...]
//
// Result-sheet URLs are listed on <tournament>/results, e.g. .../SunsetCliffsClassic/26/results/et/e-senior-npda.
// The page loads Bootstrap from a CDN the sandbox blocks; without it the tables print with no borders and
// pdfplumber finds no tables, so Bootstrap is served from a local npm copy instead.
const { chromium } = require('playwright');
const [, , out, bs, ...pairs] = process.argv;
const CDN = 'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/';
(async () => {
  const b = await chromium.launch(process.env.HTTPS_PROXY ? { proxy: { server: process.env.HTTPS_PROXY } } : {});
  for (let i = 0; i < pairs.length; i += 2) {
    const [url, file] = [pairs[i], pairs[i + 1]];
    const pg = await b.newPage();
    await pg.route(CDN + 'css/bootstrap.min.css', r => r.fulfill({ path: bs + '/css/bootstrap.min.css', contentType: 'text/css' }));
    await pg.route(CDN + 'js/bootstrap.bundle.min.js', r => r.fulfill({ path: bs + '/js/bootstrap.bundle.min.js', contentType: 'application/javascript' }));
    const resp = await pg.goto(url, { waitUntil: 'load', timeout: 90000 });
    await pg.pdf({ path: out + '/' + file, format: 'Letter', displayHeaderFooter: true,
      margin: { top: '0.5in', bottom: '0.5in', left: '0.4in', right: '0.4in' },
      headerTemplate: '<div style="font-size:8px;width:100%;padding:0 0.4in;display:flex;justify-content:space-between"><span class="date"></span><span class="title"></span><span></span></div>',
      footerTemplate: '<div style="font-size:8px;width:100%;padding:0 0.4in;display:flex;justify-content:space-between"><span class="url"></span><span><span class="pageNumber"></span>/<span class="totalPages"></span></span></div>' });
    console.log(resp.status(), file, '|', await pg.title(), '| result tables:', await pg.locator('table.table').count());
    await pg.close();
  }
  await b.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
