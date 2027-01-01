/** "What is a placebo?" -> "what-is-a-placebo", for the address of a page. Empty for a title in another script. */
export const addressFrom = (title: string, longest: number) =>
  title.normalize('NFKD').replace(/[\u0300-\u036f'’]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, longest).replace(/^-+|-+$/g, '');

/** The same rule as on the server. */
export const isAddress = (text: string) => /^[a-z0-9]+(-[a-z0-9]+)*$/.test(text);
