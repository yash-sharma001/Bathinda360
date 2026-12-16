/**
 * Pitch personalisation. Everything that names a real person lives here, so it can be changed or removed in one place.
 *
 * Name spelling follows the Mayor's official profile on mcbathinda.com (AdministrationAndAuthorities.aspx?A=2).
 *
 * The portrait is NOT bundled: place an authorised photograph at apps/web/public/brand/mayor.jpg
 * (square, at least 400×400). Until then an initials monogram is shown.
 */
export const PITCH = {
  enabled: true,
  mayorName: "Padamjeet Singh Mehta",
  mayorShort: "Mayor Mehta",
  mayorTitle: "Mayor, Municipal Corporation Bathinda",
  photo: "/brand/mayor.jpg",
  initiativeLabel: "An initiative of the Mayor of Bathinda",
  /** Written in the third person on purpose: nothing here is a quotation. Have the Mayor's office approve it before any public showing. */
  initiativeTitle: "One city, one platform — a Mayor’s initiative for a more responsive Bathinda",
  initiativeBody: [
    "Bathinda 360 is an initiative of Mayor Padamjeet Singh Mehta to bring every civic complaint, ward and department of the Municipal Corporation onto one connected platform.",
    "Residents can report a problem in Punjabi, Hindi or English and follow it until it is fixed. Every ward councillor can see what is happening in their ward, officers work from a single queue with clear deadlines, and the Mayor’s Office sees city-wide performance as it happens.",
    "It follows the principles the Mayor has set out for the corporation — transparency, openness and joint action — with a simple aim: faster resolution, fairer attention to every ward, and public accountability for results.",
  ],
  initiativePoints: ["Every complaint tracked to resolution", "All 50 wards visible to their councillors", "Open performance figures for citizens"],
};

/**
 * Bathinda district outline, simplified from OpenStreetMap relation 1948503 (© OpenStreetMap contributors, ODbL),
 * projected to a 100×100 box. Used only as a logo mark — not a survey-grade boundary.
 */
export const BATHINDA_OUTLINE = "M19.6 56.9L22.6 56.9L22.0 59.8L24.4 61.4L23.5 64.5L25.4 66.5L24.6 70.8L30.7 70.6L33.5 68.5L37.2 72.1L40.2 71.2L40.9 73.8L43.5 72.7L45.4 77.2L49.4 81.0L55.7 80.0L57.5 76.1L59.5 79.9L57.4 82.1L59.9 84.6L58.4 87.0L61.4 86.9L62.6 90.0L64.2 89.1L63.9 85.3L68.5 81.3L64.5 75.0L65.4 70.8L67.4 69.8L70.1 71.8L71.2 69.5L73.9 69.9L73.3 68.3L75.6 65.8L72.1 66.3L71.2 64.0L74.9 60.8L77.6 61.4L74.7 57.4L80.0 53.8L79.3 52.0L81.6 47.7L81.0 39.8L77.0 37.6L76.7 34.8L79.4 34.4L77.6 33.0L78.4 30.3L76.0 30.2L75.9 26.3L74.0 24.0L72.5 24.5L71.5 21.8L74.0 17.4L72.2 16.1L65.3 17.2L65.1 13.0L62.2 10.0L60.1 12.1L60.7 16.0L57.0 15.0L55.0 18.0L51.5 19.1L54.4 22.3L51.5 24.0L54.2 27.2L53.4 30.2L47.2 27.7L43.0 31.5L34.4 28.8L31.9 34.4L26.0 37.2L28.4 39.3L25.5 43.2L25.0 48.3L26.9 48.7L27.0 50.4L20.1 51.7Z";
/** Approximate position of Bathinda city inside the outline box. */
export const BATHINDA_CITY = { x: 45.0, y: 46.9 };
