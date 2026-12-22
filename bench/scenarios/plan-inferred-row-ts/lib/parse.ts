// Parsing of quantity text.

/** The quantity in text such as "3" or " 12 ", or null when the text is not a whole number. */
export function parse(text: string): number | null {
  const trimmed = text.trim();
  return /^[0-9]+$/.test(trimmed) ? Number(trimmed) : null;
}
