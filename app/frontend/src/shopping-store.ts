// The shopping list as this browser has it, and the ticks CEPI hasn't confirmed yet. Ticks are kept
// in the browser's storage, so they survive a bad connection and closing the page, and are sent when
// CEPI can be reached again. See docs/plans/shopping-list.md, Solution → In the store.

import { createContext, useContext, useSyncExternalStore } from 'react'
import { fetchShoppingList, sendTicks, SignedOutError, UnreachableError, type ShoppingItem } from './api'

/** The last tick of each item, by its id. */
type Waiting = Record<string, { version: number; ticked: boolean }>

type State = {
  /** Null until the list was loaded. Ticks that wait to be sent show already. */
  items: ShoppingItem[] | null
  /** How many ticks wait to be sent. */
  waiting: number
  /** CEPI couldn't be reached the last time. */
  offline: boolean
  /** Why the list couldn't be loaded, or a tick not saved. */
  problem: string | null
}

const RETRY_MS = 10_000

function withTicks(items: ShoppingItem[], waiting: Waiting): ShoppingItem[] {
  return items.map((item) => {
    const tick = waiting[item.id]
    // The same rule as the backend's: a tick from before more was needed doesn't count.
    const counts = tick && (tick.version === item.version || !tick.ticked)
    return counts ? { ...item, ticked: tick.ticked } : item
  })
}

export class ShoppingStore {
  private key: string
  private items: ShoppingItem[] | null = null
  private state: State = { items: null, waiting: 0, offline: false, problem: null }
  /** In place of the browser's storage, when it can't be used. */
  private memory: Waiting = {}
  private listeners = new Set<() => void>()
  /** Requests go one after the other, so that the last answer is the newest list. */
  private queue: Promise<unknown> = Promise.resolve()
  private syncing: Promise<void> | null = null
  private retry: ReturnType<typeof setTimeout> | undefined
  private onSignedOut: () => void = () => {}

  constructor(userId: string) {
    // Someone else who signs in here must not send these.
    this.key = `cepi-ticks-${userId}`
    this.state = { ...this.state, waiting: Object.keys(this.waiting()).length }
  }

  /** Sends what waits, now and whenever the connection is back. Returns how to stop. */
  start(onSignedOut: () => void): () => void {
    this.onSignedOut = onSignedOut
    const send = () => {
      if (Object.keys(this.waiting()).length > 0) void this.sync()
    }
    send()
    window.addEventListener('online', send)
    return () => {
      window.removeEventListener('online', send)
      clearTimeout(this.retry)
      this.onSignedOut = () => {}
    }
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  get = () => this.state

  /** Shows the tick at once, and sends it. */
  tick(item: ShoppingItem, ticked: boolean) {
    this.setWaiting({ ...this.waiting(), [item.id]: { version: item.version, ticked } })
    this.set({ problem: null })
    void this.sync()
  }

  /** Sends the ticks that wait and gets the newest list. */
  sync(): Promise<void> {
    // One that hasn't begun yet does for everyone who asks.
    this.syncing ??= this.inTurn(async () => {
      this.syncing = null
      clearTimeout(this.retry)
      const waiting = this.waiting()
      const ticks = Object.entries(waiting).map(([id, tick]) => ({ id, ...tick }))
      try {
        this.show(ticks.length > 0 ? await sendTicks(ticks) : await fetchShoppingList(), waiting)
      } catch (error) {
        if (error instanceof SignedOutError) return this.onSignedOut()
        if (error instanceof UnreachableError) {
          this.set({ offline: true })
          if (ticks.length > 0) this.retry = setTimeout(() => void this.sync(), RETRY_MS)
        } else {
          // CEPI refuses these ticks, now and later.
          this.forget(waiting)
          this.set({ problem: error instanceof Error ? error.message : String(error) })
        }
      }
    })
    return this.syncing
  }

  /** Makes a change that needs a connection, and shows the list that it answers with. */
  async change<T extends { items: ShoppingItem[] }>(request: () => Promise<T>): Promise<T> {
    return this.inTurn(async () => {
      const answer = await request()
      this.show(answer.items)
      return answer
    })
  }

  private inTurn<T>(request: () => Promise<T>): Promise<T> {
    const run = this.queue.then(request)
    this.queue = run.catch(() => {})
    return run
  }

  private show(items: ShoppingItem[], sent: Waiting = {}) {
    this.items = items
    this.forget(sent)
    this.set({ offline: false, problem: null })
  }

  /** Drops these, except where the user ticked again since. */
  private forget(sent: Waiting) {
    const left = Object.entries(this.waiting()).filter(
      ([id, tick]) => sent[id]?.ticked !== tick.ticked || sent[id]?.version !== tick.version,
    )
    this.setWaiting(Object.fromEntries(left))
  }

  /** Read again every time: another tab may have added some. */
  private waiting(): Waiting {
    try {
      return JSON.parse(localStorage.getItem(this.key) ?? '{}') as Waiting
    } catch {
      return this.memory
    }
  }

  private setWaiting(waiting: Waiting) {
    this.memory = waiting
    try {
      if (Object.keys(waiting).length > 0) localStorage.setItem(this.key, JSON.stringify(waiting))
      else localStorage.removeItem(this.key)
    } catch {
      // They last as long as the page then.
    }
  }

  private set(change: Partial<State>) {
    const waiting = this.waiting()
    this.state = {
      ...this.state,
      ...change,
      items: this.items && withTicks(this.items, waiting),
      waiting: Object.keys(waiting).length,
    }
    for (const listener of this.listeners) listener()
  }
}

export const ShoppingContext = createContext<ShoppingStore | null>(null)

/** The signed-in user's list, and what it says now. */
export function useShopping(): [ShoppingStore, State] {
  const store = useContext(ShoppingContext)
  if (!store) throw new Error('No shopping list here')
  return [store, useSyncExternalStore(store.subscribe, store.get)]
}
