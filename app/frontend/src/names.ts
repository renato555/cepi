/** As the backend writes the name of a pantry or shopping list item: however it is typed, the same name is the same item. */
export const asName = (typed: string) => typed.normalize('NFC').toLowerCase().trim().replace(/\s+/g, ' ')
