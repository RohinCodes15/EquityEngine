# EquityEngine: Dev Winter of Creativity Submission

## Title and domain

**EquityEngine: give where it's needed most**

- Primary category: **Social Impact & Public Innovation**
- Also fits: **Education & Learning Innovation** and **Data Science & Research**

## The problem

School donations are unequal. Schools in wealthier areas have active parent groups that raise far more money and supplies. Individual donors, companies and community drives usually give to the school closest to them or the one they already know. Schools a few miles away, where most children come from low-income families, often get much less, even though they need it most. Donors rarely know which nearby schools have the most need.

## Motivation

The U.S. Department of Education already publishes, for every public school, its address, its number of students, and how many qualify for free or reduced-price lunch, the standard measure of low income. That data sits in large government files that ordinary donors never see. We wanted to turn it into a simple tool anyone can use in under a minute.

## Who it is for

- Families and neighbors with things to give (old laptops, books, coats)
- Companies and community groups running donation drives
- Students and clubs organizing school supply drives

## The solution

You answer three questions: where are you, what are you giving, and which schools (elementary, middle, high, how far, how many stops). EquityEngine:

1. loads every public school near you from federal data,
2. ranks them by the share of students from low-income families,
3. builds a donation plan that splits your gift by how many kids in need each school has.

The plan includes a map, addresses, phone numbers, websites and a one-click Google Maps route. It also shows the difference your choice makes. For example, $1,000 near Cupertino, CA goes to schools where 86% of students are low-income, versus 14% at the closest schools.

## Key features

- City or ZIP search with autocomplete, or "use my location"
- Five kinds of gifts (laptops, books, supply kits, winter coats, money), each suggesting the right school levels
- Elementary, middle and high school filters, distance (5, 10 or 25 miles) and number of drop-offs
- Instant plan with the reason for every school
- Interactive map: nearby schools are shaded by need, and your stops are numbered
- "Closest schools vs. your plan" impact comparison
- Browse every nearby school by level, sorted by need
- Google Maps route, copy plan, print
- Works on phones, keyboard accessible, dark mode

## Technologies

- Next.js, React, TypeScript (fully static, no server)
- Leaflet with OpenStreetMap map tiles
- Python data pipeline that joins four NCES files (80,708 schools)

## How it differs from existing approaches

- Donation sites such as DonorsChoose list teacher requests; they don't tell you which schools near you need help most.
- School finder sites rank schools by test scores, for parents choosing a school, not for donors.
- EquityEngine starts from where you are and what you have, and turns federal need data into a concrete plan with a route.

## Real-world relevance

- Anyone can use it today, anywhere in 49 states and DC.
- Companies refreshing laptops, holiday coat drives and book drives can use it to place donations where they count most.
- The same method can extend to food banks, libraries or disaster relief.

## Current status

**Working:** the full website, the planning engine, search, map, route links and the national school dataset.

**Limits:**
- The data covers the 2024-25 school year.
- Pennsylvania and South Carolina suppressed their low-income counts, so their schools are not included.
- Schools using community eligibility may report 100% of students as eligible.
- The plan does not know a school's current needs, so donors should call before dropping off.

## Future improvements

- Let schools post what they need right now (for example "30 coats"), so the plan matches real requests
- Group drives: several donors share one plan
- Add private schools, libraries and food banks
- Show change over time with each new year of federal data

## Links

- Source code: https://github.com/RohinCodes15/EquityEngine
- Live demo: https://equityengine-two.vercel.app
- Demo video: _add the video link_

## External resources and AI disclosure

- **Data:** NCES Common Core of Data 2024-25 and EDGE geocodes (public domain, U.S. Department of Education).
- **Open-source libraries:** Next.js, React, Leaflet (BSD-2). Map tiles © OpenStreetMap contributors.
- **AI tools:** AI coding assistants (Claude Code) were used to help write code and documentation. _Team: edit this to describe exactly who did what._
