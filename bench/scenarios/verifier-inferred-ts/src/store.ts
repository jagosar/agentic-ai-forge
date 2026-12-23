// A tiny store of user names.

const MAX_LENGTH = 40;
const names: string[] = [];

/** Stores a user name once it is clean. */
export function save(name: string): string {
  const cleaned = clean(name);
  names.push(cleaned);
  return cleaned;
}

/** A name of 1 to 40 letters, digits, spaces or hyphens; anything else is refused. */
export function clean(name: string): string {
  const trimmed = name.trim();
  if (trimmed.length > MAX_LENGTH || !/^[\p{L}\p{N} -]+$/u.test(trimmed)) {
    throw new RangeError(`invalid name: ${JSON.stringify(name.slice(0, MAX_LENGTH))}`);
  }
  return trimmed;
}
