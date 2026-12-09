# EquityEngine: Devpost Submission (Dev Winter of Creativity)

Copy each section below into the matching Devpost field.

---

## Project name

EquityEngine

## Elevator pitch (188 of 200 characters)

Enter your city and what you're donating. EquityEngine uses federal data on 80,000+ U.S. public schools to plan drop-offs at the nearby schools with the most kids from low-income families.

## Category / theme

- **Primary: Education & Learning Innovation.** It gets learning resources (laptops, books, school supplies) to the schools that need them most. This is one of the ten theme awards.
- **Also fits:** Social Impact & Public Innovation, Data Science & Research, Software Development & Technology.

## Built with (Devpost tags)

```
next.js, react, typescript, node.js, leaflet, openstreetmap, google-maps, python, vercel, nces-data, open-data
```

If you also want to list the earlier research code that is still in the repo:

```
fastapi, pydantic, or-tools, pytest
```

## Links

- Live app: https://equityengine-two.vercel.app
- Source code: https://github.com/RohinCodes15/EquityEngine
- Demo video: _add your video link_

---

## About the project

*(Paste everything from here to the end of the file into Devpost's "About the project" box. It supports Markdown.)*

**Project:** EquityEngine
**Domain:** Education & Learning Innovation (also Social Impact & Public Innovation, and Data Science & Research)
**Try it:** https://equityengine-two.vercel.app

### Inspiration

Every winter there are coat drives, book drives and laptop donations for schools. Most of that giving goes to the school down the street, or to the school whose parents are best at fundraising. Schools in wealthier neighborhoods have parent groups that can raise hundreds of thousands of dollars a year. A school a few miles away, where most children come from low-income families, often has none of that.

The people giving aren't doing anything wrong. They just can't see which nearby schools need help most. The U.S. Department of Education already publishes that information for every public school: its address, its number of students, and how many qualify for free or reduced-price lunch, the standard measure of family income. But it sits in huge government data files that ordinary donors never open. We wanted to turn that data into an answer anyone can get in 30 seconds.

### The problem

- Donations follow wealth and convenience, not need.
- Donors don't know which nearby schools have the most students from low-income families.
- Even when they want to help, they need practical details: which schools, how much each, where they are, and who to call.

### Who it's for

- Families and neighbors with something to give (an old laptop, a box of books, winter coats)
- Companies refreshing their computers, and community groups or student clubs running donation drives
- Anyone who wants their gift to reach the kids who need it most

### What it does

You answer three simple questions:

1. **Where are you?** Type your city or ZIP code (with autocomplete) or press "Use my location".
2. **What are you giving?** Laptops, books, school supply kits, winter coats or money, and how many. Each choice suggests the right school levels: books go to elementary schools, laptops to middle and high schools.
3. **Which schools?** Elementary, middle and/or high; how far you'll go (5, 10 or 25 miles); and how many drop-offs you can make.

EquityEngine instantly builds a **donation plan**:

- **Which schools and how much each.** Schools are ranked by the share of students from low-income families, and your gift is split by how many kids in need each school has.
- **Why each school was picked:** for example, "87% of its 205 students are from low-income families."
- **The difference you make:** a comparison with giving to the closest schools. Near Cupertino, CA, the plan reaches schools where 85% of students are low-income, versus 13% at the closest schools.
- **An interactive map:** every nearby school is shaded by need, and your stops are numbered pins.
- **Everything needed to act:** address, phone number and website for every stop, a one-click **Google Maps route**, and **Copy plan** and **Print** buttons.
- **A browser of every nearby school,** split into Elementary, Middle and High tabs and sorted by need.

### Key objectives

1. Make school need visible to ordinary donors, without jargon.
2. Turn good intentions into a concrete plan in under a minute.
3. Be honest: every number comes from official data, and its limits are shown on the page.

### How we built it

- **Data pipeline (Python):** a script joins four public NCES Common Core of Data 2024-25 files (the federal record of every U.S. public school):
  - the school directory: name, address, phone, website, level and whether it's open;
  - EDGE geocodes: latitude and longitude;
  - enrollment: total students;
  - free and reduced-price lunch counts.

  It keeps the 80,708 open regular elementary, middle and high schools that have complete data.
- **Fast, serverless data:** instead of a database, schools are split into small files by map area (1° × 1° grid cells), plus a search index of cities and ZIP codes. The browser only downloads the few cells near you, so the whole site is static and free to host.
- **Website:** Next.js, React and TypeScript. The map uses Leaflet with OpenStreetMap tiles. The route button builds a Google Maps directions link.
- **Planning engine** (`plan.ts`):
  1. filter schools by level and distance;
  2. rank them by low-income share (ties: more low-income students, then closer);
  3. split the gift in proportion to low-income students, never more than one item per low-income student, rounding to whole items.

  The same split is run on the closest schools for the comparison. It's covered by unit tests.
- **Deployment:** Vercel.

### Challenges we ran into

- **We changed our idea halfway through.** We started by building an optimizer to redistribute surplus school equipment, using federal surplus auctions and E-Rate equipment requests. When we tested it on real data, the supply and demand barely overlapped: surplus was mostly Chromebooks and furniture, while requests were for network gear. Only one real lot matched. We decided a simple tool that solves a real problem beats a complex one with no real data, so we pivoted to helping donors.
- **Messy government data.** States report the same numbers differently:
  - Illinois reports only a total low-income count, with no free and reduced-price breakdown.
  - Some schools report only "direct certification" counts.
  - Pennsylvania and South Carolina suppressed their counts entirely, so we left them out and say so on the page instead of guessing.
- **A 2.3 GB file.** The enrollment file uses a zip compression method (Deflate64) that Python can't open, so we streamed it through the system `unzip` tool and filtered rows before parsing. The whole export runs in about 6 seconds.
- **80,000 schools on a free static site.** Splitting the data into map cells keeps each load small and fast.
- **Map tiles.** Our first map provider started requiring an API key, so we switched to OpenStreetMap.
- **Keeping it simple.** Earlier versions had too much jargon. We rewrote everything so someone with no background can use it.

### Accomplishments we're proud of

- It works anywhere in 48 states, DC, Puerto Rico, Guam, the U.S. Virgin Islands and the Northern Mariana Islands, on real federal data.
- It turns a 30-second form into a plan you can act on: a map, phone numbers and a route.
- It makes the impact visible. In many cities, need-based giving reaches schools with several times the share of low-income students compared with the closest schools.
- It's fast, free to host and works on phones.

### What we learned

- A clear, useful product beats a complicated one. Our first, more complex idea looked impressive but didn't match the real data.
- Public data is powerful but messy. Reading the documentation and checking state-by-state differences mattered more than the algorithm.
- Being honest about limits (missing states, community-eligibility schools reporting 100%) builds trust.

### How it differs from existing approaches

- **Donation platforms** (for example, classroom crowdfunding sites) list individual teacher requests. They don't tell you which schools near you have the most need.
- **School rating sites** rank schools by test scores, for parents choosing a school, not for donors.
- **Most donation drives** pick a school by habit or proximity.
- **EquityEngine** starts from where you are and what you have, and turns official need data into a ready-to-use plan with a route.

### Real-world applications

- Holiday coat, book and school-supply drives
- Companies donating used laptops
- Student clubs and community groups organizing donations
- Local governments or nonprofits deciding where to send resources
- The same approach could extend to food banks, libraries and disaster relief.

### Current status

**Working today:**
- the full live website;
- the national dataset of 80,708 schools;
- location search, the planning engine, the map, contact details, route, copy and print;
- unit tests.

**Known limits:**
- The data is for the 2024-25 school year.
- Pennsylvania and South Carolina are not included.
- Schools using the federal "community eligibility" program may report all students as low-income.
- The plan doesn't know a school's current needs, so the page tells donors to call before dropping off.

### What's next

- Let schools post what they need right now (for example, "30 winter coats"), so plans match real requests
- Group drives, where several donors share one plan
- Add libraries, food banks and private schools
- Update automatically with each new year of federal data

### Data, open-source and AI disclosure

- **Data:** NCES Common Core of Data 2024-25 and NCES EDGE school geocodes (U.S. Department of Education, public domain).
- **Open-source libraries:** Next.js and React (MIT), Leaflet (BSD-2-Clause). Map data © OpenStreetMap contributors (ODbL).
- **External services:** OpenStreetMap map tiles and Google Maps directions links (no API keys; we only open a public directions URL).
- **AI tools:** we used Claude Code, an AI coding assistant, to help write code, tests and documentation. Our team chose the problem, decided to pivot, made the product and design decisions, and tested and reviewed the results. *(Team: edit this paragraph so it says exactly who did what.)*

---

## Submission checklist

- [x] Project title and description complete
- [x] Category selected (Education & Learning Innovation)
- [x] Problem and solution explained
- [x] Live app and source code linked
- [ ] Screenshots uploaded to Devpost (use the four images in `docs/screenshots/`)
- [ ] Demo video recorded and linked
- [x] External data, libraries and AI use disclosed (team to confirm wording)
