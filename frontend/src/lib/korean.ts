// Korean particles chosen by the final consonant (받침) of the preceding word.
// Same rule as Python ynb.models.explain.object_particle.

const DIGIT_HAS_FINAL: Record<string, boolean> = { '0': true, '1': true, '2': false, '3': true, '4': false, '5': false, '6': true, '7': true, '8': true, '9': false };

/** true/false when decidable (Hangul syllable or digit), null otherwise (e.g. Latin letters). */
export function hasFinalConsonant(word: string): boolean | null {
  const ch = word.trimEnd().slice(-1);
  if (!ch) return null;
  const code = ch.charCodeAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) return (code - 0xac00) % 28 !== 0;
  if (ch in DIGIT_HAS_FINAL) return DIGIT_HAS_FINAL[ch]!;
  return null;
}

/** 을 / 를 / 을(를) */
export function objectParticle(word: string): string {
  const f = hasFinalConsonant(word);
  return f === null ? '을(를)' : f ? '을' : '를';
}

/** 과 / 와 / 와(과) */
export function withParticle(word: string): string {
  const f = hasFinalConsonant(word);
  return f === null ? '와(과)' : f ? '과' : '와';
}

/** 이 / 가 / 이(가) */
export function subjectParticle(word: string): string {
  const f = hasFinalConsonant(word);
  return f === null ? '이(가)' : f ? '이' : '가';
}
