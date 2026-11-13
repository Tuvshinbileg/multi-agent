import { StatusPill } from "@/components/ui/status-pill";
import { STATUSES, type Status } from "@/lib/los/domain";

export function StatusBadge({ status }: { status: Status }) {
  return <StatusPill tone={STATUSES[status].tone}>{STATUSES[status].label}</StatusPill>;
}
