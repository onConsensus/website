import { createCipheriv, createDecipheriv } from 'node:crypto';

// Public fixtures from RFC 5649 §6 and RFC 3394 §4.1.
const kek = '5840df6e29b02af1ab493b705bf16ea1ae8338f4dcc176a8';
const examples = [
  ['RFC5649-20', 'kwp', kek, 'c37b7e6492584340bed12207808941155068f738',
    '138bdeaa9b8fa7fc61f97742e72248ee5ae6ae5360d1ae6a5f54f373fa543b6a'],
  ['RFC5649-7', 'kwp', kek, '466f7250617369', 'afbeb0f07dfbf5419200f2ccb50bb24f'],
  ['RFC3394-16', 'kw', '000102030405060708090a0b0c0d0e0f',
    '00112233445566778899aabbccddeeff', '1fa68b0a8112b447aef34bd8fb5a7b829d3e862371d2cfe5'],
];

function transform(mode, hexKey, input, decrypt = false) {
  const key = Buffer.from(hexKey, 'hex');
  const padded = mode === 'kwp';
  const name = 'id-aes' + key.length * 8 + '-wrap' + (padded ? '-pad' : '');
  const iv = Buffer.from(padded ? 'a65959a6' : 'a6'.repeat(8), 'hex');
  const context = (decrypt ? createDecipheriv : createCipheriv)(name, key, iv);
  return Buffer.concat([context.update(input), context.final()]);
}

const vectors = examples.map(([vector, mode, key, hexPlain, hexWrapped]) => {
  const plain = Buffer.from(hexPlain, 'hex');
  const wrapped = Buffer.from(hexWrapped, 'hex');
  return { vector, matches_standard: transform(mode, key, plain).equals(wrapped),
    recovers_reference_plaintext: transform(mode, key, wrapped, true).equals(plain) };
});
const cases = [];
for (let n = 1; n <= 40; n++) {
  const plain = Buffer.from(Array.from({ length: n }, (_, i) => i === n - 1 ? 0 : i + 1));
  const padded = transform('kwp', kek, plain);
  const row = { input_bytes: n, kwp_bytes: padded.length, kwp_hex: padded.toString('hex'),
    kwp_round_trip: transform('kwp', kek, padded, true).equals(plain) };
  if (n >= 16 && n % 8 === 0) {
    const regular = transform('kw', kek, plain);
    row.kw_bytes = regular.length;
    row.kw_hex = regular.toString('hex');
    row.kw_round_trip = transform('kw', kek, regular, true).equals(plain);
  }
  cases.push(row);
}

const overlap = cases.filter(r => r.kw_bytes !== undefined);
const checks = {
  three_published_vectors_in_both_directions: vectors.every(v => v.matches_standard && v.recovers_reference_plaintext),
  every_kwp_length_agrees_with_formula: cases.every(r => r.kwp_bytes === 8 * (Math.ceil(r.input_bytes / 8) + 1)),
  all_40_kwp_round_trips_preserve_trailing_zero: cases.length === 40 && cases.every(r => r.kwp_round_trip),
  all_four_eligible_kw_round_trips_preserve_trailing_zero: overlap.length === 4 && overlap.every(r => r.kw_round_trip),
  equal_lengths_distinct_encodings_for_four_shared_inputs: overlap.every(r => r.kw_bytes === r.kwp_bytes && r.kw_hex !== r.kwp_hex),
};
if (!Object.values(checks).every(Boolean)) throw new Error(JSON.stringify(checks));
console.log(JSON.stringify({ public_test_kek_hex: kek, vectors, length_cases: cases, checks }, null, 2));
