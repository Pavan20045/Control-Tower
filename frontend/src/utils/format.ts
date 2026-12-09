const dateFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const numberFormatter = new Intl.NumberFormat("en-US");
const pluralRules = new Intl.PluralRules("en-US");

/** Format a YYYY-MM-DD DATE string without timezone shift. */
export function formatDateOnly(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  return dateFormatter.format(new Date(Date.UTC(y, m - 1, d)));
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const normalized = iso.endsWith("Z") ? iso : `${iso}Z`;
  return dateTimeFormatter.format(new Date(normalized));
}

export function formatNumber(n: number): string {
  return numberFormatter.format(n);
}

export function formatPlural(count: number, singular: string, plural: string): string {
  const form = pluralRules.select(count);
  return `${formatNumber(count)} ${form === "one" ? singular : plural}`;
}
