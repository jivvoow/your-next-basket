// Test fetchers built from the REAL staged synthetic artifacts (frontend/public/data),
// plus helpers to produce tampered variants.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { DataLoadError, MANIFEST_FILE, PUBLIC_FILES, type FetchBytes } from '../src/data/loader';

const DIR = resolve(__dirname, '..', 'public', 'data');

export function realFiles(): Map<string, Uint8Array> {
  return new Map([MANIFEST_FILE, ...PUBLIC_FILES].map((f) => [f, new Uint8Array(readFileSync(resolve(DIR, f)))]));
}

export function fetcherFrom(files: Map<string, Uint8Array>): FetchBytes {
  return async (f) => {
    const b = files.get(f);
    if (!b) throw new DataLoadError(`${f}: HTTP 404`);
    return b.slice().buffer as ArrayBuffer;
  };
}

const enc = new TextEncoder();
const dec = new TextDecoder();
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const readJson = (files: Map<string, Uint8Array>, f: string): any => JSON.parse(dec.decode(files.get(f)));

/** Replace a file's JSON; with `rehash` also update manifest sha256/bytes (a "consistent" tamper). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function withJson(files: Map<string, Uint8Array>, f: string, mutate: (o: any) => void, rehash: boolean): Map<string, Uint8Array> {
  const out = new Map(files);
  const obj = readJson(files, f);
  mutate(obj);
  const bytes = enc.encode(JSON.stringify(obj));
  out.set(f, bytes);
  if (rehash && f !== MANIFEST_FILE) {
    const m = readJson(out, MANIFEST_FILE);
    m.files[f] = { sha256: createHash('sha256').update(bytes).digest('hex'), bytes: bytes.byteLength };
    out.set(MANIFEST_FILE, enc.encode(JSON.stringify(m)));
  }
  return out;
}
