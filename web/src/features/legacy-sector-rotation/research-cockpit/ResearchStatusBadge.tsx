import { ShieldCheck } from "lucide-react";
import type { Availability } from "./api";
const labels:Record<Availability,string>={available:"可用",partial:"部分可用",not_available:"不可用"};
export function ResearchStatusBadge({ status }: { status?:Availability }) {
  return <span className="research-status-badge"><ShieldCheck size={13} aria-hidden="true" />只读{status ? ` · ${labels[status]}` : ""}</span>;
}
