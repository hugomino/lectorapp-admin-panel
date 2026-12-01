import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { parseAmazonLink, untaggedProductUrl } from './amazonUrl.js';

const script = createRequire(import.meta.url)('../scripts/amazon-enrich/amazonUrl.js');

test('parseAmazonLink normaliza y pone la etiqueta configurada', () => {
  for (const raw of [
    'https://www.amazon.es/dp/8413623642',
    'https://www.amazon.es/dp/8413623642?tag=otra-21&ref=x',
    'http://amazon.es/Titulo-Libro/dp/8413623642/ref=sr_1_1?keywords=a',
    '  https://www.amazon.es/gp/product/8413623642/  ',
    'https://m.amazon.es/gp/aw/d/8413623642',
  ]) {
    assert.equal(parseAmazonLink(raw, 'nueva-21').url, 'https://www.amazon.es/dp/8413623642?tag=nueva-21');
  }
  assert.equal(parseAmazonLink('https://www.amazon.es/dp/842067415x', 'a-21').asin, '842067415X');
  assert.equal(parseAmazonLink('https://www.amazon.es/dp/B0DCK69695', 'a-21').asin, 'B0DCK69695');
});

test('parseAmazonLink sin etiqueta configurada respeta la pegada y exige una', () => {
  assert.equal(parseAmazonLink('https://www.amazon.es/dp/8413623642?tag=vieja-21', '').tag, 'vieja-21');
  assert.match(parseAmazonLink('https://www.amazon.es/dp/8413623642', undefined).error, /etiqueta/);
  assert.match(parseAmazonLink('https://www.amazon.es/dp/8413623642?tag=mala%26x', '').error, /etiqueta/);
});

test('parseAmazonLink rechaza cortos, otras tiendas, imitaciones y lo que no es una ficha', () => {
  for (const raw of ['https://amzn.to/3TlHbbL', 'https://link.amazon/B0cIHXisv', 'https://a.co/d/abc', 'https://amzn.eu/d/abc']) {
    assert.match(parseAmazonLink(raw, 'a-21').error, /cortos/);
  }
  for (const raw of ['https://www.amazon.com/dp/B0DCK69695', 'https://www.amazon.com.mx/dp/B0DCK69695', 'https://www.amazon.co.uk/dp/B0DCK69695']) {
    assert.match(parseAmazonLink(raw, 'a-21').error, /otra tienda/);
  }
  for (const raw of ['https://amazon.es.malo.com/dp/8413623642', 'https://noamazon.es/dp/8413623642', 'https://www.google.es/dp/8413623642']) {
    assert.match(parseAmazonLink(raw, 'a-21').error, /no parece/);
  }
  for (const raw of ['https://www.amazon.es/s?k=dune', 'https://www.amazon.es/dp/84136236420', 'https://www.amazon.es/dp/ABCDEFGHIJ', 'https://www.amazon.es/']) {
    assert.match(parseAmazonLink(raw, 'a-21').error, /ficha/);
  }
  for (const raw of ['', null, 'hola', 'javascript:alert(1)']) assert.ok(parseAmazonLink(raw, 'a-21').error);
});

test('untaggedProductUrl quita la etiqueta y da null si no sabe el producto; igual en el panel y en el script', () => {
  const cases = [
    ['https://www.amazon.es/dp/8493442607?tag=hugomino0b-21', 'https://www.amazon.es/dp/8493442607'],
    ['https://www.amazon.es/Titulo/dp/842067415X/ref=x?tag=a-21', 'https://www.amazon.es/dp/842067415X'],
    ['https://amzn.to/3TlHbbL', null],
    ['https://link.amazon/B0cIHXisv', null],
    ['https://www.amazon.com/dp/B0DCK69695', null],
    ['javascript:alert(1)', null],
    ['', null],
    [null, null],
  ];
  for (const [raw, expected] of cases) {
    assert.equal(untaggedProductUrl(raw), expected);
    assert.equal(script.untaggedProductUrl(raw), expected);
  }
});
