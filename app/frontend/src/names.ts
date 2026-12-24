/** As the backend writes the name of a grocery: however it is typed, the same name is the same item. */
export const asName = (typed: string) => typed.normalize('NFC').toLowerCase().trim().replace(/\s+/g, ' ')

/** In lower case and without accents, to find "češnjak" for "cesnjak" (the backend's `language.plain`). */
export const plain = (text: string) =>
  text.toLowerCase().replaceAll('đ', 'd').normalize('NFKD').replace(/\p{Mn}/gu, '')
