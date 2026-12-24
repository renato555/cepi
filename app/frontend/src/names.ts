const LIST = new Intl.ListFormat('en-GB', { type: 'conjunction' })

/** "Ana", "Ana and Ben", "Ana, Ben and Cleo" */
export const listOf = (names: string[]) => LIST.format(names)

/** As the backend writes the name of a grocery: however it is typed, the same name is the same item. */
export const asName = (typed: string) => typed.normalize('NFC').toLowerCase().trim().replace(/\s+/g, ' ')
