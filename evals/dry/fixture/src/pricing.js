// Prices of the yearly reading, in cents.
export const MONTHLY_PRICE = 199

export function yearPrice(months) {
  const discount = months >= 12 ? 0.8 : 1
  return Math.round(months * MONTHLY_PRICE * discount)
}

export function formatPrice(cents) {
  return `$${(cents / 100).toFixed(2)}`
}
