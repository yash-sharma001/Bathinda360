# Data assumptions

This page sets out what in the demo is fictional, what is a working assumption, and what must come from the Municipal Corporation or other authorities before real use.

## Everything in the demo dataset is fictional

The demo seed (`python -m app.seed.run --reset`) creates **only fictional records**. Each one has `is_demo = true`, and every screen and export that shows them carries a **DEMO DATA** label.

| Data | What the demo contains | What it is **not** |
|---|---|---|
| People | Invented names; `@demo.bathinda360.example` email addresses (a reserved, non-routable domain); fictional phone numbers (the demo citizen is 9000000001) | Real residents, officers or councillors |
| Complaints | Generated from templates across categories and wards, with random but plausible timings | Real grievances or real complaint volumes |
| Wards | **50 wards** named "Sample Ward 01–50", drawn as a regular **grid** over the Bathinda area | Official ward boundaries. The count of 50 matches the number of councillors listed on Punjab Digital MC House; the shapes are invented. |
| Departments and categories | Typical municipal departments and complaint types with *sample* SLA hours | The Corporation's actual department structure or official SLAs |
| Sanitation | Vehicles, routes, workers, attendance and collection logs; vehicle positions are **simulated** while in demo mode | Real fleet, staff or GPS data |
| Infrastructure | Sample streetlights, roads, drains and water assets with invented conditions | Real asset registers |
| Projects | Invented projects, contractors ("Demo Contractor A (fictional)" …), budgets and expenditure | Real works, real contractors or real public spending |
| Analytics | Computed live from the records above | Official statistics. Every figure shows its period, its freshness and whether demo data is included. |

## Real public information used

| Item | Source | Use |
|---|---|---|
| Mayor's name and title (Padamjeet Singh Mehta) | MC Bathinda official website, Mayor profile page | Initiative label and Mayor's dashboard greeting |
| Mayor's photograph | Supplied by the project team | Shown on the home page, login and Mayor's dashboard. **Use only with the Mayor's office's permission;** do not publish the repository with the photo until then. |
| City outline in the logo | OpenStreetMap (© OpenStreetMap contributors, ODbL), relation 1948503, simplified | Brand mark only; not used for any measurement |
| Map tiles | OpenStreetMap | Base map, with attribution shown on the map |
| Existing services and links | Public pages of MC Bathinda, mSeva, Digital MC House and BDA (see [existing-services.md](existing-services.md)) | "Official services" page; links to the authorised services |

## Working assumptions (to be confirmed)

1. **Wards:** Bathinda MC has 50 wards. Each complaint belongs to exactly one ward, worked out from its map location.
2. **One councillor per ward,** who can see everything about their own ward but cannot run operations.
3. **The Mayor's role is oversight.** Operational changes are made by the Commissioner, department heads and field officers.
4. **SLA hours per category** are sample values, to be replaced by the Corporation's citizen charter.
5. **Escalation:** level 1 goes to the department head at the deadline; level 2 goes to the Commissioner 24 hours later. Both are configurable in the admin console.
6. **Authority:** municipal matters belong to the MC; some categories (for example BDA-developed colonies) may belong to BDA. Categories carry an `authority` field so that a complaint for another authority can be identified and referred. **The MC and BDA are separate authorities.**
7. **Existing systems remain the system of record** for transactions they already handle, such as payments, certificates and building plans. Bathinda 360 links to them and does not reproduce them.

## Data the Corporation would need to supply

| Data | Format | Loads into |
|---|---|---|
| Official ward boundaries | GeoJSON or Shapefile (WGS 84) | `wards.boundary`, `boundary_source = OFFICIAL` |
| Councillor list by ward | CSV | Staff accounts (role Ward Councillor) |
| Departments, officers, field staff | CSV | Admin console / users |
| Complaint categories and SLAs (citizen charter) | CSV | `complaint_categories` |
| Sanitation fleet, routes and schedules | CSV, plus optional GPS feed | Sanitation tables |
| Asset registers (streetlights, roads, drains) | CSV or GIS layers | `infrastructure_assets` |
| Approved project list for public display | CSV | `municipal_projects` (with `data_source` set) |
| Historical complaints (optional) | CSV export or API | Integration Hub, de-duplicated by source ID |
