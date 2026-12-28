import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useForm, type Resolver } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button, Card, ErrorBox, Field, Loading, PageHeader, SelectInput, TextInput } from "../components/ui";
import { VariantPicker } from "../components/VariantPicker";
import { api, errorMessage, fieldErrors } from "../services/api";

// ---- configuration types -------------------------------------------------------

export type FieldKind =
  | "text" | "textarea" | "email" | "password" | "money" | "qty" | "number" | "month" | "date" | "select" | "checkbox" | "variant";

export interface FieldDef {
  name: string;
  label: string;
  kind: FieldKind;
  required?: boolean;
  hint?: string;
  options?: { value: string; label: string }[];
  /**
   * Load select options from an endpoint instead of listing them. A function builds the URL from the
   * other field values, so the list can depend on another choice (return null to wait until it is known).
   */
  optionsFrom?: string | ((values: Values) => string | null);
  /** Set when the endpoint returns { items: [...] } (a paginated list). */
  optionsKey?: "items";
  optionLabel?: string;
  /** Build the option text from the whole item (overrides optionLabel). */
  optionLabelFn?: (item: Record<string, unknown>) => string;
  default?: string | boolean | (() => string);
  /** Show this field only when another field has a given value. */
  showIf?: { field: string; equals: string };
  /** Send null (not an empty string) when left blank. */
  nullable?: boolean;
  maxLength?: number;
  minLength?: number;
  createOnly?: boolean;
  editOnly?: boolean;
}

export interface FormConfig {
  title: string;
  description?: string;
  listPath: string;
  fields: FieldDef[];
  createUrl?: string;
  updateUrl?: (id: string) => string;
  /** Used for editing: loads the record. Use loadPick when the endpoint returns a list. */
  loadUrl?: (id: string) => string;
  loadPick?: (data: unknown, id: string) => Record<string, unknown> | undefined;
  /** Title used when editing (the route has an id). Defaults to title. */
  editTitle?: string;
  /** A single settings record with no id. Saved with PUT to this URL. */
  singleton?: { url: string };
  toPayload?: (values: Values, ctx: { editing: boolean; requestId: string }) => Record<string, unknown>;
}

export type Values = Record<string, string | boolean>;

// ---- helpers -------------------------------------------------------------------

const FORMATS: Partial<Record<FieldKind, { re: RegExp; message: string }>> = {
  money: { re: /^\d+(\.\d{1,2})?$/, message: "Enter an amount such as 120 or 120.50" },
  qty: { re: /^\d+(\.\d{1,3})?$/, message: "Enter a quantity such as 10 or 2.5" },
  number: { re: /^\d+$/, message: "Enter a whole number" },
  month: { re: /^\d{4}-(0[1-9]|1[0-2])$/, message: "Use the format YYYY-MM" },
  date: { re: /^\d{4}-\d{2}-\d{2}$/, message: "Choose a date" },
  email: { re: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, message: "Enter a valid email address" },
};

function visible(field: FieldDef, values: Values, editing: boolean): boolean {
  if (field.createOnly && editing) return false;
  if (field.editOnly && !editing) return false;
  if (field.showIf && values[field.showIf.field] !== field.showIf.equals) return false;
  return true;
}

function defaultValue(field: FieldDef): string | boolean {
  if (typeof field.default === "function") return field.default();
  if (field.default !== undefined) return field.default;
  return field.kind === "checkbox" ? false : "";
}

/** Validation rules are evaluated for visible fields only, so hidden fields never block the form. */
function buildSchema(fields: FieldDef[], editing: boolean) {
  return z.record(z.union([z.string(), z.boolean()])).superRefine((values, ctx) => {
    for (const field of fields) {
      if (!visible(field, values, editing) || field.kind === "checkbox") continue;
      const raw = values[field.name];
      const text = typeof raw === "string" ? raw.trim() : "";
      const isRequired = field.required && !(field.kind === "password" && editing);
      if (text === "") {
        if (isRequired) ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field.name], message: `${field.label} is required` });
        continue;
      }
      if (field.maxLength && text.length > field.maxLength) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field.name], message: `Use at most ${field.maxLength} characters` });
      }
      if (field.minLength && text.length < field.minLength) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field.name], message: `Use at least ${field.minLength} characters` });
      }
      if (field.kind === "password" && text.length < 8) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field.name], message: "Use at least 8 characters" });
      }
      const format = FORMATS[field.kind];
      if (format && !format.re.test(text)) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field.name], message: format.message });
      }
    }
  });
}

function defaultPayload(fields: FieldDef[], values: Values, editing: boolean): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const field of fields) {
    if (!visible(field, values, editing)) continue;
    const raw = values[field.name];
    if (field.kind === "checkbox") {
      out[field.name] = Boolean(raw);
      continue;
    }
    const text = typeof raw === "string" ? raw.trim() : "";
    if (text === "") {
      if (field.nullable) out[field.name] = null;
      else if (["text", "textarea", "email"].includes(field.kind)) out[field.name] = "";
      continue; // optional numbers, dates and blank passwords are left out so the server default applies
    }
    out[field.name] = field.kind === "number" ? Number(text) : text;
  }
  return out;
}

function fromRecord(fields: FieldDef[], record: Record<string, unknown>): Values {
  const out: Values = {};
  for (const field of fields) {
    const value = record[field.name];
    if (field.kind === "checkbox") out[field.name] = Boolean(value ?? true);
    else if (field.kind === "variant") out[field.name] = typeof value === "string" ? value : "";
    else out[field.name] = value === null || value === undefined ? "" : String(value);
  }
  return out;
}

// ---- component -----------------------------------------------------------------

export function ResourceFormPage({ config }: { config: FormConfig }) {
  const params = useParams();
  const id = params.id;
  const editing = Boolean(id) || Boolean(config.singleton);
  const navigate = useNavigate();

  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [optionMap, setOptionMap] = useState<Record<string, { value: string; label: string }[]>>({});
  const [variantLabels, setVariantLabels] = useState<Record<string, string>>({});
  const [requestId] = useState(() => crypto.randomUUID());

  const schema = useMemo(() => buildSchema(config.fields, editing), [config, editing]);

  const defaults = useMemo(() => {
    const out: Values = {};
    for (const f of config.fields) out[f.name] = defaultValue(f);
    return out;
  }, [config]);

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    setError,
    watch,
    formState: { errors },
  } = useForm<Values>({
    defaultValues: defaults,
    resolver: zodResolver(schema) as unknown as Resolver<Values>,
  });
  const values = watch();

  // Load select options that come from other endpoints. A source can depend on other fields.
  const sourceUrls: Record<string, string | null> = {};
  for (const f of config.fields) {
    if (!f.optionsFrom) continue;
    sourceUrls[f.name] = typeof f.optionsFrom === "function" ? f.optionsFrom(values) : f.optionsFrom;
  }
  const sourceKey = JSON.stringify(sourceUrls);
  const lastUrls = useRef<Record<string, string | null | undefined>>({});

  useEffect(() => {
    const urls: Record<string, string | null> = JSON.parse(sourceKey);
    // When a source changes after a choice was made (e.g. another supplier was picked), drop the old choice.
    for (const [name, url] of Object.entries(urls)) {
      const before = lastUrls.current[name];
      if (before && before !== url) setValue(name, "");
      lastUrls.current[name] = url;
    }
    const entries = Object.entries(urls);
    if (entries.length === 0) return;
    let cancelled = false;
    type OptionPair = [string, { value: string; label: string }[]];
    Promise.all(
      entries.map(([name, url]): Promise<OptionPair> => {
        if (!url) return Promise.resolve<OptionPair>([name, []]);
        const field = config.fields.find((f) => f.name === name) as FieldDef;
        return api.get(url).then((r) => {
          const list = (field.optionsKey ? (r.data as { items: Record<string, unknown>[] }).items : r.data) as Record<string, unknown>[];
          const label = field.optionLabel ?? "name";
          const text = (item: Record<string, unknown>) => (field.optionLabelFn ? field.optionLabelFn(item) : String(item[label]));
          return [name, list.map((item) => ({ value: String(item.id), label: text(item) }))] as OptionPair;
        });
      }),
    )
      .then((pairs) => {
        if (!cancelled) setOptionMap((prev) => ({ ...prev, ...Object.fromEntries(pairs) }));
      })
      .catch((e) => {
        if (!cancelled) setLoadError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [sourceKey, config, setValue]);

  // Load the record when editing.
  useEffect(() => {
    if (!editing) return;
    const url = config.singleton ? config.singleton.url : id && config.loadUrl ? config.loadUrl(id) : null;
    if (!url) return;
    setLoading(true);
    api
      .get<unknown>(url)
      .then((r) => {
        const record = config.loadPick ? config.loadPick(r.data, id as string) : (r.data as Record<string, unknown>);
        if (!record) {
          setLoadError("This record could not be found.");
          return;
        }
        const next = fromRecord(config.fields, record);
        reset({ ...defaults, ...next });
        const variantField = config.fields.find((f) => f.kind === "variant");
        if (variantField && record.sku) setVariantLabels({ [variantField.name]: String(record.sku) });
      })
      .catch((e) => setLoadError(errorMessage(e)))
      .finally(() => setLoading(false));
  }, [config, id, editing, defaults, reset]);

  async function onSubmit(form: Values) {
    setServerError(null);
    const payload = config.toPayload
      ? config.toPayload(form, { editing, requestId })
      : defaultPayload(config.fields, form, editing);
    setSaving(true);
    try {
      if (config.singleton) await api.put(config.singleton.url, payload);
      else if (editing && id && config.updateUrl) await api.put(config.updateUrl(id), payload);
      else if (config.createUrl) await api.post(config.createUrl, payload);
      navigate(config.listPath, { replace: true });
    } catch (err) {
      setServerError(errorMessage(err));
      const fields = fieldErrors(err);
      for (const [name, message] of Object.entries(fields)) {
        if (config.fields.some((f) => f.name === name)) setError(name, { message });
      }
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loading label="Loading..." />;
  if (loadError) {
    return (
      <>
        <ErrorBox message={loadError} />
        <Link className="text-sm text-brand-700 underline" to={config.listPath}>Back to list</Link>
      </>
    );
  }

  function renderField(field: FieldDef) {
    if (!visible(field, values, editing)) return null;
    const error = errors[field.name]?.message as string | undefined;
    const label = field.required ? `${field.label} *` : field.label;
    const reg = register(field.name);

    switch (field.kind) {
      case "textarea":
        return (
          <Field key={field.name} label={label} error={error} hint={field.hint}>
            <textarea className="input min-h-[80px]" {...reg} />
          </Field>
        );
      case "select": {
        const options = field.options ?? optionMap[field.name] ?? [];
        return (
          <Field key={field.name} label={label} error={error} hint={field.hint}>
            <SelectInput {...reg} options={options} placeholder={field.nullable || !field.required ? "None" : "Choose..."} />
          </Field>
        );
      }
      case "checkbox":
        return (
          <label key={field.name} className="flex items-center gap-2 self-end text-sm">
            <input type="checkbox" className="h-4 w-4" {...reg} /> {field.label}
          </label>
        );
      case "variant":
        return (
          <div key={field.name} className="md:col-span-2">
            <Field label={label} error={error} hint={field.hint}>
              <VariantPicker
                selectedLabel={variantLabels[field.name]}
                onClear={() => {
                  setValue(field.name, "");
                  setVariantLabels((prev) => ({ ...prev, [field.name]: "" }));
                }}
                onPick={({ variantId, label: picked }) => {
                  setValue(field.name, variantId, { shouldValidate: true });
                  setVariantLabels((prev) => ({ ...prev, [field.name]: picked }));
                }}
              />
            </Field>
          </div>
        );
      default: {
        const type = field.kind === "password" ? "password" : field.kind === "date" ? "date" : field.kind === "email" ? "email" : "text";
        const inputMode = field.kind === "money" || field.kind === "qty" ? "decimal" : field.kind === "number" ? "numeric" : undefined;
        return (
          <Field key={field.name} label={label} error={error} hint={field.hint}>
            <TextInput type={type} inputMode={inputMode} maxLength={field.maxLength} autoComplete={field.kind === "password" ? "new-password" : undefined} {...reg} />
          </Field>
        );
      }
    }
  }

  return (
    <>
      <PageHeader title={editing && config.editTitle ? config.editTitle : config.title} description={config.description} actions={<Link to={config.listPath}><Button variant="secondary">Back</Button></Link>} />
      <ErrorBox message={serverError} />
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <Card>
          <div className="grid gap-4 md:grid-cols-2">{config.fields.map(renderField)}</div>
          <div className="mt-6 flex justify-end gap-2">
            <Link to={config.listPath}><Button variant="secondary">Cancel</Button></Link>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving..." : editing ? "Save changes" : "Save"}
            </Button>
          </div>
        </Card>
      </form>
    </>
  );
}

