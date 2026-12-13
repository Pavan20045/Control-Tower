import { useState } from "react";
import { Link } from "react-router-dom";
import { ViewState } from "../../components/ViewState";
import { parseApiError } from "../../utils/errors";
import { useGetExceptionsQuery } from "../exceptions/exceptionsApi";
import { orderTimelinePath } from "../orders/orderPaths";
import styles from "./CatalogExceptions.module.css";

const PAGE_SIZE = 20;
type Scope = { location_id: number } | { sku_id: number };

export function CatalogExceptions({
  scope,
  count,
  emptyTitle,
}: {
  scope: Scope;
  count?: number;
  emptyTitle: string;
}) {
  const [requestedPage, setPage] = useState(1);
  const lastPage = Math.max(1, Math.ceil((count ?? 0) / PAGE_SIZE));
  const page = count === undefined ? requestedPage : Math.min(requestedPage, lastPage);
  const query = useGetExceptionsQuery({ ...scope, status: "open", page, page_size: PAGE_SIZE });
  if (query.isFetching && !query.currentData) return <ViewState state={{ status: "loading" }} />;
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
  const rows = query.currentData ?? [];
  if (!rows.length) return <ViewState state={{ status: "empty", title: emptyTitle }} />;

  return (
    <div className={styles.panel}>
      <div className={styles.scroll}>
        <table>
          <thead>
            <tr>
              <th>Order</th>
              <th>Type</th>
              <th>Severity</th>
              <th>Message</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((issue) => (
              <tr key={issue.id}>
                <td>
                  <Link to={orderTimelinePath(issue.order_number, issue.order_id)}>
                    {issue.order_number ?? `Order #${issue.order_id}`}
                  </Link>
                </td>
                <td>{issue.type}</td>
                <td>{issue.severity}</td>
                <td>{issue.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(page > 1 || (count === undefined ? rows.length === PAGE_SIZE : page < lastPage)) && (
        <nav aria-label="Exception pages" className={styles.pagination}>
          <button type="button" onClick={() => setPage(page - 1)} disabled={page === 1}>
            Previous
          </button>
          <span>
            Page {page}
            {count === undefined ? "" : ` of ${lastPage}`}
          </span>
          <button
            type="button"
            onClick={() => setPage(page + 1)}
            disabled={count === undefined ? rows.length < PAGE_SIZE : page >= lastPage}
          >
            Next
          </button>
        </nav>
      )}
    </div>
  );
}
