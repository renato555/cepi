/** The signed-in user's recipes. Until recipes are in the database (T2, T3), always empty. */
export default function Gallery() {
  return (
    <main className="page">
      <section className="empty">
        <h2>No recipes yet</h2>
        <p>Your recipes will show up here once they are imported.</p>
      </section>
    </main>
  )
}
