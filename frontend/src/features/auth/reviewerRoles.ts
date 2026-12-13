import type { Role } from "../../types/api";

export type ReviewerRole = Exclude<Role, "guest">;
export const reviewerRoles = ["supervisor", "planner", "support"] as const;
export const roleLabels: Record<Role, string> = {
  supervisor: "Supervisor",
  planner: "Planner",
  support: "Support",
  guest: "Read-only demo",
};

export function roleHome(role: Role) {
  return role === "supervisor" ? "/supervisor" : "/orders";
}
