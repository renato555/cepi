/** What is on the table that day, behind what is written: the photo, a plate without one, or an empty place. */
export default function DayPicture({ photo, planned }: { photo: string | null | undefined; planned: boolean }) {
  if (photo) return <img className="day-photo" src={photo} alt="" />
  return <span className={planned ? 'plate' : 'plate plate-empty'} aria-hidden="true" />
}
