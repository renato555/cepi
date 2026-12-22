import type { ReactNode } from 'react'
import Modal from './Modal'

type Props = { title: string; busy?: boolean; onClose: () => void; children: ReactNode }

/** Something to fill in over the page. */
export default function Dialog(props: Props) {
  return <Modal {...props} className="entry-dialog" />
}
