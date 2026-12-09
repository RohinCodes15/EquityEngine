import Demo from "./Demo";
import Planner from "./Planner";
import demo from "../data/demo.json";
import type { DemoData } from "../lib/types";

const data = demo as DemoData;

export default function HomePage() {
  return (
    <>
      <nav className="nav">
        <div className="nav-inner">
          <span className="brand">EquityEngine</span>
          <div className="nav-links">
            <a href="#demo">See it</a>
            <a href="#planner">Try it</a>
            <a href="https://github.com/RohinCodes15/EquityEngine">Code</a>
          </div>
        </div>
      </nav>

      <main>
        <header className="hero">
          <h1>
            Got extra stuff?
            <br />
            <span className="green">Share it fairly.</span>
          </h1>
          <p className="lede">
            When schools give away old computers or Wi-Fi gear, the first few to ask usually get
            everything. EquityEngine splits it so <b>every school that asks gets some</b>.
          </p>
          <div className="hero-stats">
            <div>
              <span className="hs-num">4</span>
              <span className="hs-label">schools helped by first come, first served</span>
            </div>
            <span className="hs-arrow" aria-hidden="true">→</span>
            <div>
              <span className="hs-num green">33</span>
              <span className="hs-label">schools helped by EquityEngine, same 216 boxes</span>
            </div>
          </div>
        </header>

        <Demo data={data} />
        <Planner />

        <section className="panel" aria-labelledby="how">
          <p className="step-tag">3 · How it works</p>
          <h2 id="how">Three simple steps</h2>
          <ol className="steps">
            <li>
              <span className="num-badge">1</span>
              <b>Find the extras</b>
              <span>Lists of things schools and the government no longer need.</span>
            </li>
            <li>
              <span className="num-badge">2</span>
              <b>Find who needs them</b>
              <span>Public requests schools file when they need equipment.</span>
            </li>
            <li>
              <span className="num-badge">3</span>
              <b>Share fairly</b>
              <span>The school getting the least still gets as much as possible.</span>
            </li>
          </ol>
        </section>

        <footer className="foot">
          Real data: GSA Auctions (Wi-Fi boxes), USAC E-Rate requests (schools&rsquo; needs), NCES
          (school records). Bigger box counts are &ldquo;what if&rdquo; examples.
        </footer>
      </main>
    </>
  );
}
