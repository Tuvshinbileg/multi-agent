"use client";

import { defineComponent, useIsStreaming, useTriggerAction } from "@openuidev/react-lang";
import { useEffect, useRef, useState } from "react";
import { z } from "zod/v4";
import { FilePlus2Icon } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SUBMIT_APPLICATION, type SubmitApplicationParams } from "@/lib/los/actions";
import {
  EMPLOYMENT_CODES,
  EMPLOYMENT_TYPES,
  LOAN_TYPE_CODES,
  LOAN_TYPES,
  formatMNT,
  type ApplicationInput,
  type CreatedApplication,
  type FieldErrors,
} from "@/lib/los/domain";
import { Panel, PanelHeader } from "./ui";

const prefillSchema = z.object({
  last_name: z.string().optional(),
  first_name: z.string().optional(),
  phone: z.string().optional(),
  employment_type: z.enum(EMPLOYMENT_CODES).optional(),
  monthly_income: z.number().optional(),
  loan_type: z.enum(LOAN_TYPE_CODES).optional(),
  amount: z.number().optional(),
  term_months: z.number().optional(),
});

type Prefill = z.infer<typeof prefillSchema>;

function initialValues(prefill?: Prefill): ApplicationInput {
  return {
    last_name: prefill?.last_name ?? "",
    first_name: prefill?.first_name ?? "",
    register_no: "",
    phone: prefill?.phone ?? "",
    employment_type: prefill?.employment_type ?? "",
    monthly_income: prefill?.monthly_income ?? null,
    loan_type: prefill?.loan_type ?? "",
    amount: prefill?.amount ?? null,
    term_months: prefill?.term_months ?? null,
  };
}

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error && <span className="text-xs text-destructive">{error}</span>}
    </div>
  );
}

function LoanApplicationFormView({ prefill }: { prefill?: Prefill }) {
  const trigger = useTriggerAction();
  const isStreaming = useIsStreaming();
  const [values, setValues] = useState(() => initialValues(prefill));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [created, setCreated] = useState<CreatedApplication | null>(null);

  const touched = useRef(new Set<keyof ApplicationInput>());

  // Props stream in progressively; copy late-arriving prefill into fields the user hasn't edited.
  const prefillKey = JSON.stringify(prefill ?? {});
  useEffect(() => {
    const next = initialValues(prefill);
    setValues((v) => {
      const merged = { ...v };
      for (const key of Object.keys(next) as (keyof ApplicationInput)[]) {
        if (!touched.current.has(key)) (merged as Record<string, unknown>)[key] = next[key];
      }
      return merged;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefillKey]);

  const disabled = submitting || created !== null;

  const set = <K extends keyof ApplicationInput>(key: K, value: ApplicationInput[K]) => {
    touched.current.add(key);
    setValues((v) => ({ ...v, [key]: value }));
    setErrors((e) => ({ ...e, [key]: undefined }));
  };
  const num = (raw: string) => (raw === "" ? null : Number(raw));
  const invalid = (key: keyof ApplicationInput) => (errors[key] ? true : undefined);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setErrors({});
    const params: SubmitApplicationParams = {
      values,
      onResult: (result) => {
        setSubmitting(false);
        if (result.ok) setCreated(result.application);
        else setErrors(result.errors);
      },
    };
    trigger("Зээлийн хүсэлт илгээх", undefined, { type: SUBMIT_APPLICATION, params });
  };

  return (
    <Panel>
      <PanelHeader
        icon={FilePlus2Icon}
        title="Зээлийн хүсэлт"
        subtitle="Харилцагчийн мэдээллийг бөглөөд илгээнэ үү. Мэдээлэл шууд системд хадгалагдана."
      />
      {created ? (
        <Alert className="border-emerald-500/25 bg-emerald-500/10 text-emerald-800 dark:text-emerald-300">
          <AlertDescription className="text-emerald-800 dark:text-emerald-300">
            <p>
              Хүсэлт <b>#{created.id}</b> амжилттай бүртгэгдлээ — {LOAN_TYPES[created.loan_type].label},{" "}
              {formatMNT(created.amount)}, {created.term_months} сар.
            </p>
          </AlertDescription>
        </Alert>
      ) : null}
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 @md:grid-cols-2">
        <Field label="Овог" id="last_name" error={errors.last_name}>
          <Input
            id="last_name"
            aria-invalid={invalid("last_name")}
            value={values.last_name}
            disabled={disabled}
            onChange={(e) => set("last_name", e.target.value)}
          />
        </Field>
        <Field label="Нэр" id="first_name" error={errors.first_name}>
          <Input
            id="first_name"
            aria-invalid={invalid("first_name")}
            value={values.first_name}
            disabled={disabled}
            onChange={(e) => set("first_name", e.target.value)}
          />
        </Field>
        <Field label="Регистрийн дугаар" id="register_no" error={errors.register_no}>
          <Input
            id="register_no"
            aria-invalid={invalid("register_no")}
            placeholder="УБ12345678"
            value={values.register_no}
            disabled={disabled}
            onChange={(e) => set("register_no", e.target.value.toUpperCase())}
          />
        </Field>
        <Field label="Утас" id="phone" error={errors.phone}>
          <Input
            id="phone"
            aria-invalid={invalid("phone")}
            placeholder="99112233"
            inputMode="tel"
            value={values.phone}
            disabled={disabled}
            onChange={(e) => set("phone", e.target.value)}
          />
        </Field>
        <Field label="Ажил эрхлэлт" id="employment_type" error={errors.employment_type}>
          <Select
            value={values.employment_type}
            disabled={disabled}
            onValueChange={(v) => set("employment_type", v as ApplicationInput["employment_type"])}
          >
            <SelectTrigger id="employment_type" aria-invalid={invalid("employment_type")} className="w-full">
              <SelectValue placeholder="Сонгох…" />
            </SelectTrigger>
            <SelectContent>
              {EMPLOYMENT_CODES.map((code) => (
                <SelectItem key={code} value={code}>
                  {EMPLOYMENT_TYPES[code]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Сарын орлого (₮)" id="monthly_income" error={errors.monthly_income}>
          <Input
            id="monthly_income"
            aria-invalid={invalid("monthly_income")}
            type="number"
            min={0}
            value={values.monthly_income ?? ""}
            disabled={disabled}
            onChange={(e) => set("monthly_income", num(e.target.value))}
          />
        </Field>
        <Field label="Зээлийн төрөл" id="loan_type" error={errors.loan_type}>
          <Select
            value={values.loan_type}
            disabled={disabled}
            onValueChange={(v) => set("loan_type", v as ApplicationInput["loan_type"])}
          >
            <SelectTrigger id="loan_type" aria-invalid={invalid("loan_type")} className="w-full">
              <SelectValue placeholder="Сонгох…" />
            </SelectTrigger>
            <SelectContent>
              {LOAN_TYPE_CODES.map((code) => (
                <SelectItem key={code} value={code}>
                  {LOAN_TYPES[code].label} (≤ {LOAN_TYPES[code].maxTerm} сар)
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Зээлийн дүн (₮)" id="amount" error={errors.amount}>
          <Input
            id="amount"
            aria-invalid={invalid("amount")}
            type="number"
            min={0}
            value={values.amount ?? ""}
            disabled={disabled}
            onChange={(e) => set("amount", num(e.target.value))}
          />
        </Field>
        <Field label="Хугацаа (сар)" id="term_months" error={errors.term_months}>
          <Input
            id="term_months"
            aria-invalid={invalid("term_months")}
            type="number"
            min={0}
            value={values.term_months ?? ""}
            disabled={disabled}
            onChange={(e) => set("term_months", num(e.target.value))}
          />
        </Field>
        {errors._form && (
          <Alert variant="destructive" className="@md:col-span-2">
            <AlertDescription>{errors._form}</AlertDescription>
          </Alert>
        )}
        <div className="flex justify-end @md:col-span-2">
          <Button type="submit" size="lg" disabled={disabled || isStreaming}>
            {created ? "Илгээгдсэн" : submitting ? "Илгээж байна…" : "Хүсэлт илгээх"}
          </Button>
        </div>
      </form>
    </Panel>
  );
}

export const LoanApplicationForm = defineComponent({
  name: "LoanApplicationForm",
  description:
    "Fixed loan application form (last name, first name, register number, phone, employment, monthly income, loan type, amount, term). Fields are hard-coded; only pass prefill values the user already stated. Never prefill register_no. Submission goes directly to the LOS API, not to you.",
  props: z.object({
    prefill: prefillSchema.optional(),
  }),
  component: ({ props }) => <LoanApplicationFormView prefill={props.prefill} />,
});
