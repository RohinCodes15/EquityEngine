# EquityEngine

**Give where it's needed most.** Live: https://equityengine-two.vercel.app

Most school donations go to the closest school or the one with the most active parents. Schools a few miles away, where most kids come from low-income families, get left out. EquityEngine finds them and plans your drop-offs.

![EquityEngine donation plan](docs/screenshots/2-plan.png)

## How to use it

1. **Where are you?** Type your city or ZIP, or use your location.
2. **What are you giving?** Laptops, books, school supply kits, winter coats or money, and how many.
3. **Which schools?** Elementary, middle and/or high, how far you will drive, and how many drop-offs.

You get a donation plan right away:
- which schools to give to and how much each gets;
- why: the share of each school's students from low-income families;
- a map, address, phone number and website for every stop;
- a one-click Google Maps route, plus copy and print;
- how your plan compares with giving to the closest schools.

Example: $1,000 near Cupertino, CA goes to two middle schools where **86%** of students are low-income. Giving to the two closest middle schools would reach schools where **14%** are.

| Start | Schools near you | On a phone |
| --- | --- | --- |
| ![Home](docs/screenshots/1-home.png) | ![School browser](docs/screenshots/3-schools.png) | ![Mobile plan](docs/screenshots/4-mobile.png) |

## How the plan is made

1. Load every public school within your distance (up to 25 miles) at the levels you picked.
2. Rank them by the share of students eligible for free or reduced-price lunch (ties: more low-income students, then closer).
3. Choose your top drop-offs and split the gift in proportion to each school's low-income students, never more than one item per low-income student, in whole items.

The same split is run on the closest schools to show the difference.

## Data

NCES Common Core of Data 2024-25 (U.S. Department of Education, public domain):
- school directory: name, address, phone, website, level;
- EDGE geocodes: location;
- membership: total students;
- free and reduced-price lunch counts.

That covers **80,708 open regular public schools** in 48 states, DC and four U.S. territories. Pennsylvania and South Carolina suppressed their low-income counts for 2024-25, so they are not included.

Rebuild the data with `cd backend && python -m app.data.export_schools`. It writes `frontend/public/data/`: schools in 1x1 degree map cells, plus a city and ZIP search index.

## Run it

```bash
cd frontend && npm install && npm run dev     # http://localhost:3000
npm test                                      # planning engine tests
```

The site is fully static: no server or API keys. The map uses OpenStreetMap tiles.

## Repository

```
frontend/                  Next.js website
  src/app/Planner.tsx      Location search, form, plan, school browser
  src/app/SchoolMap.tsx    Leaflet map
  src/lib/plan.ts          The planning engine
  src/lib/schools.ts       Loads schools by location, distance, search
  public/data/             Exported school data
backend/app/data/export_schools.py   Builds public/data from NCES files
backend/                   Earlier research: surplus-equipment matching and an OR-Tools allocation engine
docs/                      Research log and reports from that earlier work
```
