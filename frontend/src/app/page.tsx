import Planner from "./Planner";

export default function HomePage() {
  return (
    <>
      <nav className="nav">
        <div className="nav-inner">
          <span className="brand">EquityEngine</span>
          <span className="nav-note">Real data on 80,000+ U.S. public schools</span>
        </div>
      </nav>

      <main>
        <header className="hero">
          <h1>
            Give where it&rsquo;s <span className="accent">needed most.</span>
          </h1>
          <p className="lede">
            Most school donations go to the closest school or the one with the most active
            parents. Schools a few miles away, where most kids come from low-income families, get
            left out. EquityEngine finds them and plans your drop-offs.
          </p>
        </header>

        <Planner />

        <section className="panel how" aria-labelledby="how">
          <h2 id="how">How it works</h2>
          <ol className="steps">
            <li>
              <span className="num-badge">1</span>
              <b>Find nearby schools</b>
              <span>Every public school near you, from U.S. Department of Education records.</span>
            </li>
            <li>
              <span className="num-badge">2</span>
              <b>Find the most need</b>
              <span>We rank schools by the share of students who qualify for free or reduced-price lunch.</span>
            </li>
            <li>
              <span className="num-badge">3</span>
              <b>Split it fairly</b>
              <span>More goes to schools with more kids in need, with addresses, phone numbers and a route.</span>
            </li>
          </ol>
        </section>

        <footer className="foot">
          School data: NCES Common Core of Data 2024&ndash;25 (U.S. Department of Education).
          &ldquo;Low-income&rdquo; means eligible for free or reduced-price lunch. Call a school before
          you drop off. Pennsylvania and South Carolina did not report low-income counts for 2024&ndash;25,
          so their schools are not included yet.
        </footer>
      </main>
    </>
  );
}
