// The name of the product, and what an app is called beside it. No React here, so
// tests/test_brand.py can run it as it is.

export const BRAND = "Redoubt";

/** An app's name where the page already says "Redoubt": "Home" for "Redoubt Home". */
export const short = (called: string) => {
  const rest = called.startsWith(`${BRAND} `) ? called.slice(BRAND.length + 1).trim() : "";
  return rest || called;
};
