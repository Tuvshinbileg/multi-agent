"use client";

import { defineComponent, useIsStreaming } from "@openuidev/react-lang";
import { z } from "zod/v4";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { EMPLOYMENT_CODES, EMPLOYMENT_TYPES, formatMNT } from "@/lib/los/domain";
import { KeyValue, Panel, PanelHeader, PanelSkeleton } from "./ui";

const applicantSchema = z.object({
  fullName: z.string(),
  registerMasked: z.string(),
  phone: z.string().optional(),
  employmentType: z.enum(EMPLOYMENT_CODES).optional(),
  monthlyIncome: z.number().optional(),
  customerSince: z.string().optional(),
  activeLoans: z.number().optional(),
  overdueLoans: z.number().optional(),
});

/** Avatar, name and key facts. Shared by ApplicantCard and LoanLookup. */
export function ApplicantDetails(props: z.infer<typeof applicantSchema>) {
  const initials = (props.fullName ?? "")
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2);
  return (
    <>
      <div className="flex items-center gap-3">
        <Avatar size="lg">
          <AvatarFallback className="bg-blue-500/15 font-semibold text-blue-700 dark:text-blue-300">
            {initials}
          </AvatarFallback>
        </Avatar>
        <PanelHeader title={props.fullName} subtitle={`Регистр: ${props.registerMasked}`} />
      </div>
      <dl className="grid grid-cols-2 gap-3 @lg:grid-cols-3">
        {props.phone && <KeyValue label="Утас" value={props.phone} />}
        {props.employmentType && <KeyValue label="Ажил эрхлэлт" value={EMPLOYMENT_TYPES[props.employmentType]} />}
        {props.monthlyIncome != null && <KeyValue label="Сарын орлого" value={formatMNT(props.monthlyIncome)} />}
        {props.customerSince && <KeyValue label="Харилцагч болсон" value={props.customerSince} />}
        {props.activeLoans != null && <KeyValue label="Идэвхтэй зээл" value={props.activeLoans} />}
        {props.overdueLoans != null && (
          <KeyValue
            label="Хугацаа хэтэрсэн"
            value={
              <span className={props.overdueLoans > 0 ? "text-destructive" : undefined}>{props.overdueLoans}</span>
            }
          />
        )}
      </dl>
    </>
  );
}

function ApplicantCardView(props: z.infer<typeof applicantSchema>) {
  const isStreaming = useIsStreaming();
  if (!props.fullName && isStreaming) return <PanelSkeleton title="Зээлдэгч" lines={2} />;
  return (
    <Panel>
      <ApplicantDetails {...props} />
    </Panel>
  );
}

export const ApplicantCard = defineComponent({
  name: "ApplicantCard",
  description:
    'Applicant summary. registerMasked must be the masked value from the tool result (e.g. "УБ****12"), never a full register number. monthlyIncome in MNT. customerSince is YYYY-MM-DD.',
  props: applicantSchema,
  component: ({ props }) => <ApplicantCardView {...props} />,
});
