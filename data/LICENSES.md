# Data licenses and terms evidence (verified 2026-12-08 / 2026-12-09 UTC)

Only the sources below were used for the schools and demand datasets. Quotes were read from the
live pages or API metadata on the retrieval date; nothing is paraphrased as a quote.

## NCES Common Core of Data (schools) - USED

- Files: CCD Directory v.1a, School Characteristics v.1a, Lunch Program Eligibility v.2a,
  Membership v.1a (all school year 2024-25) from `https://nces.ed.gov/ccd/Data/zip/`, plus EDGE
  public school geocodes 2024-25 from `https://nces.ed.gov/programs/edge/data/`.
- Terms: `https://nces.ed.gov/about/public-access-research` (the `/help/` URL redirects there),
  section "Permission to Replicate Information":
  "Unless stated otherwise, all information on the U.S. Department of Education's IES website at
  http://ies.ed.gov is in the public domain and may be reproduced, published, linked to, or
  otherwise used without IES' permission. This statement does not pertain to information at
  websites other than http://ies.ed.gov ... The following citation should be used when referencing
  all IES products: U.S. Department of Education. Institute of Education Sciences."
- Caveat: that statement is written for the IES website; NCES is part of IES, and the CCD files
  carry no separate license text. The `nces.ed.gov/ccd/files.asp` page showed no license wording.
- robots.txt (`https://nces.ed.gov/robots.txt`): for `User-Agent: *` the only disallowed paths are
  `/programs/coe/2005/section2/tableXLS.asp`, `/blogs/*search`, `/collegenavigator/`,
  `/ccd/schoolsearch/`, `/ccd/districtsearch/`, `/globallocator/`. `/ccd/Data/zip/` and
  `/programs/edge/data/` are not disallowed. Our robots check recorded `robots_allowed: true`.
- Citation used in every school record: U.S. Department of Education. Institute of Education
  Sciences. National Center for Education Statistics. Common Core of Data (CCD), Public
  Elementary/Secondary School Universe Survey, 2024-25, and EDGE public school geocodes 2024-25.
- Not used: Urban Institute Education Data Portal API. `https://educationdata.urban.org/robots.txt`
  reads "User-agent: * / Crawl-delay: 1 / Allow: / / Disallow: /api/", so the API path is
  disallowed for automated clients. Its ODC-By license text was not read.

## USAC E-Rate Form 470 open data (demand) - USED

- Datasets on `https://opendata.usac.org` (Socrata): `jp7a-89nd` (Form 470 basic information),
  `39tn-hjzv` (services requested), `7i5i-83qf` (supplemental entity information).
- License evidence, `https://opendata.usac.org/api/views/{id}.json` for each of the three ids:
  `license: {"name": "Public Domain"}`, `licenseId: "PUBLIC_DOMAIN"`,
  `attribution: "Universal Service Administrative Company"`, `attributionLink: "http://usac.org"`,
  `provenance: "official"`.
- Dataset descriptions: "This dataset contains information about the services requested within
  each FCC Form 470, including the service type, function, and manufacturer ..." and "This
  dataset contains data for the last 10 years."
- Field definition used for status: `allowable_contract_date` = "Earliest date on which an
  applicant can sign a contract for contracted services or enter into an arrangement for tariffed
  (T) or month to-month (MTM) services with a service provider is 28 days after the certified
  date." It is the end of the minimum bidding window, not an expiry or a fulfilment status.
- robots.txt (`https://opendata.usac.org/robots.txt`): `User-agent: *`, `Crawl-delay: 1`; the
  Disallow rules cover `/browse?...`, `/page/...`, `/catalog/...` query forms, `/api/odata/`,
  `/api/collocate*` and similar. `/resource/<id>.json` is not disallowed. Our robots check recorded
  `robots_allowed: true`; requests were spaced at least 1 second apart. No app token was created
  or used.
- Privacy: only whitelisted non-personal columns were requested (no contact, authorized-person,
  certifier names, emails or phone numbers).
- Not reviewed: the portal's separate website terms-of-use page. The dataset-level license above is
  the evidence relied on.
- Citation: Universal Service Administrative Company (USAC), Open Data: E-Rate Open Competitive
  Bidding Basic Information and Services Requested (FCC Form 470), and E-Rate Supplemental Entity
  Information. https://opendata.usac.org. Public Domain.

## DonorsChoose via Hugging Face mirror `udayl/donors_choose_data` - BLOCKED, NOT INGESTED

- `https://huggingface.co/robots.txt` allows crawling (`User-agent: * / Allow: /`).
- `https://huggingface.co/api/datasets/udayl/donors_choose_data` (retrieved 2026-12-09 UTC)
  returned tags `size_categories:100K<n<1M, format:csv, modality:tabular, modality:text,
  library:datasets, library:dask, library:mlcroissant, library:polars, region:us`, author `udayl`,
  created 2022-12-12, files `resources.csv`, `train_data.csv`, `preprocessed_final.csv`,
  `glove_vectors` and others. There is no `license:` tag and no `cardData`.
- `https://huggingface.co/datasets/udayl/donors_choose_data/raw/main/README.md` returned HTTP 404
  ("Entry not found"): no dataset card, so no license or terms text exists to quote.
- Conclusion: no license text permits this use or storing an extract, and the mirror is
  unofficial. Not downloaded, not ingested. Official DonorsChoose pages were not retried.

## Not used (not evaluated for this run)

- Eastmont SD 206 E-Rate page and RFP PDFs, and the Pawnee OK Chromebook award: not ingested, no
  terms read. The district surplus sources are covered in the inventory manifests.
- Aggregators (civiciq, rfpschoolwatch, govly) and GovDeals, PublicSurplus and Municibid: not
  scraped, by instruction.
