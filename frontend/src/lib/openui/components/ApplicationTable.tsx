"use client";

import { defineComponent, useIsStreaming } from "@openuidev/react-lang";
import { z } from "zod/v4";
import { ClipboardListIcon } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  APPLICATION_COLUMNS as COL,
  LOAN_TYPE_CODES,
  LOAN_TYPES,
  STATUS_CODES,
  STATUSES,
  formatDate,
  formatMNT,
} from "@/lib/los/domain";
import { ApplicationList, CaseIdLink, EvaluateButton } from "./rows";
import { Badge, Panel, PanelHeader, PanelSkeleton } from "./ui";

const rowSchema = z.object({
  id: z.number(),
  applicant: z.string(),
  loanType: z.enum(LOAN_TYPE_CODES),
  amount: z.number(),
  status: z.enum(STATUS_CODES),
  submittedAt: z.string(),
});

function ApplicationTableView(props: { title: string; rows: z.infer<typeof rowSchema>[]; subtitle?: string }) {
  // Rows stream in field by field; skip ones whose id has not arrived yet.
  const isStreaming = useIsStreaming();
  const rows = (props.rows ?? []).filter((r) => r?.id != null);
  if (rows.length === 0 && isStreaming) return <PanelSkeleton title={props.title || "Хүсэлтүүд"} lines={4} />;
  return (
    <Panel>
      <PanelHeader
        icon={ClipboardListIcon}
        title={props.title}
        subtitle={props.subtitle ?? `${rows.length} хүсэлт · дугаар дээр дарж кейсийг нээнэ`}
      />
      <ApplicationList
        className="@md:hidden"
        items={rows.map((r) => ({
          id: r.id,
          title: r.applicant,
          meta: [LOAN_TYPES[r.loanType]?.label ?? r.loanType, formatMNT(r.amount), formatDate(r.submittedAt)]
            .filter(Boolean)
            .join(" · "),
          status: r.status && STATUSES[r.status] && (
            <Badge tone={STATUSES[r.status].tone}>{STATUSES[r.status].label}</Badge>
          ),
        }))}
      />
      <div className="hidden @md:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{COL.id}</TableHead>
              <TableHead>{COL.applicant}</TableHead>
              <TableHead className="hidden @lg:table-cell">{COL.loanType}</TableHead>
              <TableHead className="text-right">{COL.amount}</TableHead>
              <TableHead className="hidden @3xl:table-cell">{COL.submittedAt}</TableHead>
              <TableHead>{COL.status}</TableHead>
              <TableHead>
                <span className="sr-only">Үйлдэл</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id}>
                <TableCell>
                  <CaseIdLink id={r.id} />
                </TableCell>
                <TableCell>{r.applicant}</TableCell>
                <TableCell className="hidden @lg:table-cell">
                  {LOAN_TYPES[r.loanType]?.label ?? r.loanType ?? "…"}
                </TableCell>
                <TableCell className="text-right tabular-nums">{formatMNT(r.amount)}</TableCell>
                <TableCell className="hidden @3xl:table-cell tabular-nums text-muted-foreground">
                  {formatDate(r.submittedAt)}
                </TableCell>
                <TableCell>
                  {r.status && STATUSES[r.status] ? (
                    <Badge tone={STATUSES[r.status].tone}>{STATUSES[r.status].label}</Badge>
                  ) : (
                    r.status
                  )}
                </TableCell>
                <TableCell className="text-right">
                  <EvaluateButton id={r.id} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {rows.length === 0 && !isStreaming && (
        <p className="py-6 text-center text-sm text-muted-foreground">Хүсэлт олдсонгүй.</p>
      )}
    </Panel>
  );
}

export const ApplicationTable = defineComponent({
  name: "ApplicationTable",
  description:
    'List of loan applications from search_applications. The number opens the case workspace; the row\'s "Үнэлэх" button asks you to evaluate that application. amount in MNT, submittedAt is YYYY-MM-DD.',
  props: z.object({
    title: z.string(),
    rows: z.array(rowSchema),
    subtitle: z.string().optional(),
  }),
  component: ({ props }) => <ApplicationTableView {...props} />,
});
