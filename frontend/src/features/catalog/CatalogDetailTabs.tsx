import styles from "./CatalogDetailPanels.module.css";

export function CatalogDetailTabs<T extends string>({
  selected,
  tabs,
  onSelect,
}: {
  selected: T;
  tabs: ReadonlyArray<readonly [T, string]>;
  onSelect: (key: T) => void;
}) {
  return (
    <div className={styles.tabs}>
      {tabs.map(([key, label]) => (
        <button
          key={key}
          type="button"
          aria-pressed={selected === key}
          onClick={() => onSelect(key)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
