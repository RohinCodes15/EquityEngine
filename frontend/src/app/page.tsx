import Demo from "./Demo";
import demo from "../data/demo.json";
import type { DemoData } from "../lib/types";

const data = demo as DemoData;

export default function HomePage() {
  return (
    <main>
      <div className="eyebrow">EquityEngine</div>
      <h1>Share surplus school equipment fairly.</h1>
      <p className="lede">
        Schools and agencies throw away working equipment while nearby districts are asking for
        the same thing. EquityEngine matches the surplus to real requests and splits it so every
        district that asked gets a share, not just whoever asked first.
      </p>

      <section aria-labelledby="how">
        <h2 id="how">How it works</h2>
        <div className="steps">
          <div className="step">
            <b>1. Find surplus</b>
            <span>Collect surplus lists from school districts and federal auctions.</span>
          </div>
          <div className="step">
            <b>2. Match to need</b>
            <span>Match each lot to districts that asked for that kind of device (E-Rate requests).</span>
          </div>
          <div className="step">
            <b>3. Allocate fairly</b>
            <span>An optimizer (Google OR-Tools) gives the worst-off district the biggest share it can, then serves as many units as possible.</span>
          </div>
        </div>
      </section>

      <Demo data={data} />

      <section aria-labelledby="data">
        <h2 id="data">About the data</h2>
        <ul className="notes">
          <li>Supply: a real GSA Auctions lot of used access points. Demand: real E-Rate Form 470 requests from Oklahoma school districts (FY2026–27). School records: NCES.</li>
          <li>&ldquo;First come, first served&rdquo; serves requests in the order they were filed.</li>
          <li>The larger supply amounts are what-if scenarios on the same districts. Only the first one is the real lot.</li>
          <li>No real prices or shipping costs are in the data, so this demo compares units and fairness only.</li>
        </ul>
      </section>
    </main>
  );
}
