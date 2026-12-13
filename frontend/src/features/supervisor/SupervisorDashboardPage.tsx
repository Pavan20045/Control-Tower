import { SupervisorResults } from "./SupervisorResults";
import { DashboardFilters } from "./DashboardFilters";
import { SupervisorHero } from "./SupervisorHero";
import { WarehouseIntelligenceReport } from "./WarehouseIntelligenceReport";
import { useSupervisorDashboard } from "./useSupervisorDashboard";
import styles from "./SupervisorDashboard.module.css";
export function SupervisorDashboardPage() {
  const view = useSupervisorDashboard();
  const { query, options, data, locationId, filterError } = view;
  return (
    <div className={styles.dashboard}>
      <SupervisorHero
        freshness={data?.generated_at}
        fetching={query.isFetching}
        disabled={query.isFetching || !!filterError || query.isUninitialized}
        refresh={() => void query.refetch()}
      />
      <WarehouseIntelligenceReport
        locations={options?.locations ?? []}
        currentLocation={locationId}
      />
      <DashboardFilters view={view} />
      <SupervisorResults view={view} />
    </div>
  );
}
