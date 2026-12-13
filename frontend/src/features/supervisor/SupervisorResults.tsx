import { ViewState } from "../../components/ViewState";
import { parseApiError } from "../../utils/errors";
import { IssueList } from "./IssueList";
import { SupervisorCharts } from "./SupervisorCharts";
import { SupervisorKpis } from "./SupervisorKpis";
import { WarehouseOverview } from "./WarehouseOverview";
import type { DashboardView } from "./useSupervisorDashboard";
export function SupervisorResults({ view }: { view: DashboardView }) {
  const { query, data, locationId, filterError, update } = view;
  if (filterError) return <p role="alert">{filterError}</p>;
  if (query.isError)
    return (
      <ViewState
        state={{
          status: "error",
          message: parseApiError(query.error).message,
          onRetry: query.refetch,
        }}
      />
    );
  if (!data)
    return <ViewState state={{ status: "loading", label: "Loading supervisor dashboard…" }} />;
  return (
    <>
      <IssueList
        issues={data.issues}
        onPage={(value) => update({ issue_page: String(value) }, true)}
      />
      <section aria-labelledby="supervisor-overview-heading">
        <h2 id="supervisor-overview-heading">Operations overview</h2>
        <SupervisorKpis kpis={data.kpis} />
      </section>
      <WarehouseOverview
        data={data}
        locationId={locationId}
        select={(id) => update({ location_id: String(id) })}
      />
      <section aria-labelledby="supervisor-analytics-heading">
        <h2 id="supervisor-analytics-heading">Operational analytics</h2>
        <SupervisorCharts
          charts={data.charts}
          onWarehouse={(id) => update({ location_id: String(id) })}
          onSeverity={(id, value) => update({ location_id: id ? String(id) : "", severity: value })}
          onSku={(id) => update({ sku_id: String(id) })}
        />
      </section>
    </>
  );
}
