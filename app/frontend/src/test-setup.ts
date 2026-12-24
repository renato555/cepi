import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'
import { setLanguage } from './language'

// Vitest globals are off, so Testing Library can't register its own cleanup: unmount after each test.
afterEach(cleanup)

// The next test starts in English, and without a choice in the browser.
afterEach(() => {
  setLanguage('en')
  document.cookie = 'cepi_language=; path=/; max-age=0'
})

// jsdom has no layout, so it doesn't implement scrolling; the pages only use it for convenience.
window.scrollTo = () => {}

// jsdom knows <dialog> but can't open one as a modal.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true
}
