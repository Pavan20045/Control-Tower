import styles from "./StatusText.module.css";

type Tone = "ok" | "warn" | "danger" | "neutral";

const TONE_MAP: Record<string, Tone> = {
  CONFIRMED: "ok",
  SHIPPED: "ok",
  HIGH: "danger",
  CRITICAL: "danger",
  PARTIALLY_SHIPPED: "warn",
  FULFILLING: "warn",
  MED: "warn",
  CANCELED: "neutral",
  DRAFT: "neutral",
  LOW: "neutral",
};

export function StatusText({ value, tone }: { value: string; tone?: Tone }) {
  const resolved = tone ?? TONE_MAP[value] ?? "neutral";
  return <span className={`${styles.badge} ${styles[resolved]}`}>{value}</span>;
}
