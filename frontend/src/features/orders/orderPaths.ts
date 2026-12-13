/** Shareable URLs use order numbers; existing links may still contain numeric IDs. */
export function orderDetailPath(orderNumber: string): string {
  const encoded = encodeURIComponent(orderNumber);
  if (orderNumber === "." || orderNumber === "..") {
    return "/orders/by-number?number=" + encoded;
  }
  return "/orders/" + encoded + (/^\d+$/.test(orderNumber) ? "?by=number" : "");
}

export function orderTimelinePath(orderNumber: string | null | undefined, orderId: number): string {
  return orderNumber ? orderDetailPath(orderNumber) : "/orders/" + orderId;
}

export function readOrderReference(pathname: string, search: string): number | string | undefined {
  const segment = pathname.match(/^\/orders\/([^/]+)\/?$/)?.[1];
  if (!segment) return undefined;
  const params = new URLSearchParams(search);
  const explicit = segment === "by-number" ? params.get("number") : null;
  let value: string;
  try {
    value = explicit ?? decodeURIComponent(segment);
  } catch {
    return undefined;
  }
  if (!value || value.length > 64) return undefined;
  if (explicit === null && params.get("by") !== "number" && /^\d+$/.test(value)) {
    const id = Number(value);
    return Number.isSafeInteger(id) && id > 0 && id <= 2_147_483_647 ? id : undefined;
  }
  return value;
}
