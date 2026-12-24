const DATE = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' })

/** "24 Dec 2026" */
export const shortDate = (date: string) => DATE.format(new Date(date))
