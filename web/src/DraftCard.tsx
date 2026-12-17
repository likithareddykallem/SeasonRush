import { useMemo, useState } from "react";
import { api, ApiError, type Draft, type Edits, type OrderRecord, type Shop, type Verdict } from "./api";
import { fmtDate, itemLabel, t, type Key, type Lang } from "./strings";

type Props = { rec: OrderRecord; shop: Shop | null; lang: Lang; onSaved: () => void; onError: (e: unknown) => void };

const EMPTY: Draft = {
  customer: { name: { value: null, source: null }, phone: { value: null, source: null }, language: "te" },
  items: [],
  measurements: [],
  delivery_date: { value: null, source: null },
  trial_date: { value: null, source: null },
  price: { value: null, source: null },
  advance_paid: { value: null, source: null },
  uncertain_fields: [],
  questions_for_tailor: [],
  checks: [],
};

function waLink(phone: string, text: string): string {
  let digits = phone.replace(/\D/g, "");
  if (digits.length === 10) digits = `91${digits}`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

function Quote({ source, lang }: { source: string | null | undefined; lang: Lang }) {
  return (
    <p className="mt-1 rounded-lg bg-stone-100 px-3 py-2 text-sm text-stone-700">
      {source ? (
        <>
          <span className="font-semibold">{t(lang, "source")}: </span>“{source}”
        </>
      ) : (
        <span className="italic">{t(lang, "noSource")}</span>
      )}
    </p>
  );
}

function Field(props: {
  label: string;
  source?: string | null;
  flagged: boolean;
  problem?: string;
  lang: Lang;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className={`rounded-xl border-2 p-3 ${props.flagged ? "border-amber-400 bg-amber-50" : "border-stone-200 bg-white"}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-stone-600">
          {props.flagged && <span aria-label={t(props.lang, "checkThis")}>⚠️ </span>}
          {props.label}
        </span>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className="min-h-11 min-w-11 rounded-lg text-xl active:bg-stone-200"
          aria-label={t(props.lang, "source")}
        >
          🔍
        </button>
      </div>
      {props.children}
      {open && <Quote source={props.source} lang={props.lang} />}
      {open && props.problem && <p className="mt-1 text-sm text-amber-800">⚠️ {props.problem}</p>}
    </div>
  );
}

const input = "mt-1 w-full rounded-lg border border-stone-300 px-3 py-3 text-lg";

export function VerdictBanner(props: {
  v: Verdict;
  lang: Lang;
  onOffer?: (date: string) => void;
}) {
  const { v, lang } = props;
  if (v.missing?.length) {
    const fields = v.missing.map((m) => t(lang, (m === "items" ? "items" : "delivery") as Key)).join(", ");
    return <div className="rounded-xl bg-stone-200 p-4 text-lg">📅 {t(lang, "missing", { fields })}</div>;
  }
  const vars = {
    date: fmtDate(v.requested_date, lang),
    finish: fmtDate(v.finish_by, lang),
    booked: v.booked_hours ?? 0,
    avail: v.available_hours ?? 0,
  };
  if (v.fits) {
    return (
      <div className="rounded-xl bg-green-700 p-4 text-white" role="status">
        <p className="text-xl font-bold">✅ {t(lang, "fitsTitle", vars)}</p>
        <p className="mt-1">{t(lang, "fitsDetail", vars)}</p>
      </div>
    );
  }
  const m = v.move_suggestion;
  return (
    <div className="rounded-xl bg-red-700 p-4 text-white" role="alert">
      <p className="text-xl font-bold">⛔ {t(lang, "noTitle", vars)}</p>
      <p className="mt-1">{t(lang, "noDetail", vars)}</p>
      {v.suggested_date && props.onOffer && (
        <button
          type="button"
          onClick={() => props.onOffer!(v.suggested_date!)}
          className="mt-3 w-full rounded-xl bg-white px-4 py-4 text-xl font-bold text-red-800 active:bg-red-100"
        >
          👉 {t(lang, "offer", { date: fmtDate(v.suggested_date, lang) })}
        </button>
      )}
      {m && (
        <p className="mt-3 text-sm opacity-90">
          {t(lang, "moveIdea", {
            date: vars.date,
            customer: m.customer,
            from: fmtDate(m.from, lang),
            to: fmtDate(m.to, lang),
          })}
        </p>
      )}
      {!!v.newly_late?.length && (
        <p className="mt-2 text-sm opacity-90">{t(lang, "lateWarn", { ids: (v.newly_late_names ?? v.newly_late).join(", ") })}</p>
      )}
    </div>
  );
}

export function DraftCard({ rec, shop, lang, onSaved, onError }: Props) {
  const d = rec.draft ?? EMPTY;
  const flagged = useMemo(() => new Set([...(d.uncertain_fields ?? []), ...(d.checks ?? []).map((c) => c.field)]), [d]);
  const problem = (field: string) => d.checks?.find((c) => c.field === field)?.problem;
  const [name, setName] = useState(d.customer.name.value ?? "");
  const [phone, setPhone] = useState(d.customer.phone.value ?? "");
  const [items, setItems] = useState(d.items.map((i) => ({ type: i.type, qty: i.qty, notes: i.notes })));
  const [delivery, setDelivery] = useState(d.delivery_date.value ?? "");
  const [trial, setTrial] = useState(d.trial_date.value ?? "");
  const [price, setPrice] = useState(d.price.value?.toString() ?? "");
  const [advance, setAdvance] = useState(d.advance_paid.value?.toString() ?? "");
  const [verdict, setVerdict] = useState<Verdict | undefined>(rec.verdict);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const custLang = (["te", "hi", "en"].includes(d.customer.language) ? d.customer.language : lang) as Lang;

  async function recheck(date: string) {
    setDelivery(date);
    if (!date) return;
    setChecking(true);
    try {
      setVerdict((await api.check(rec.orderId, date)).verdict);
    } catch (e) {
      onError(e);
    } finally {
      setChecking(false);
    }
  }

  async function confirm() {
    const edits: Edits = {
      customer: name,
      phone,
      items,
      delivery_date: delivery || undefined,
      trial_date: trial || null,
      price: price === "" ? null : Number(price),
      advance_paid: advance === "" ? null : Number(advance),
      language: custLang,
    };
    setSaving(true);
    try {
      await api.confirm(rec.orderId, edits);
      onSaved();
    } catch (e) {
      onError(e instanceof ApiError && e.status === 400 ? new Error(e.message) : e);
    } finally {
      setSaving(false);
    }
  }

  const reply = t(custLang, "reply", {
    name: name || "",
    item: items[0] ? itemLabel(items[0].type, custLang) : "",
    date: fmtDate(delivery, custLang),
    shop: shop?.name ?? "",
  });
  const balance = price !== "" ? Math.max(Number(price) - Number(advance || 0), 0) : null;
  const sourceText = rec.transcript || rec.input_text;

  return (
    <div className="space-y-3">
      {verdict && <VerdictBanner v={verdict} lang={lang} onOffer={recheck} />}
      {checking && <p className="text-center text-stone-500">{t(lang, "stage_checking")}</p>}

      <Field label={t(lang, "customer")} source={d.customer.name.source} flagged={flagged.has("customer.name")} problem={problem("customer.name")} lang={lang}>
        <input className={input} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label={t(lang, "phone")} source={d.customer.phone.source} flagged={flagged.has("customer.phone")} problem={problem("customer.phone")} lang={lang}>
        <input className={input} inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
      </Field>

      {items.map((it, i) => (
        <Field key={i} label={`${t(lang, "items")} ${items.length > 1 ? i + 1 : ""}`} source={d.items[i]?.source} flagged={flagged.has(`items[${i}]`)} problem={problem(`items[${i}]`)} lang={lang}>
          <div className="mt-1 flex gap-2">
            <select
              className={`${input} mt-0 flex-1`}
              value={it.type}
              onChange={(e) => setItems(items.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}
            >
              {Object.keys(shop?.catalog ?? { [it.type]: 1 }).map((k) => (
                <option key={k} value={k}>
                  {itemLabel(k, lang)}
                </option>
              ))}
            </select>
            <input
              className={`${input} mt-0 w-20 text-center`}
              type="number"
              min={1}
              value={it.qty}
              onChange={(e) => setItems(items.map((x, j) => (j === i ? { ...x, qty: Math.max(1, Number(e.target.value)) } : x)))}
            />
          </div>
          {it.notes && <p className="mt-1 text-stone-600">{it.notes}</p>}
        </Field>
      ))}

      {d.measurements.length > 0 && (
        <div className="rounded-xl border-2 border-stone-200 bg-white p-3">
          <p className="text-sm font-medium text-stone-600">📏 {t(lang, "measurements")}</p>
          <ul className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1">
            {d.measurements.map((m, i) => (
              <li key={i} className={`text-lg ${flagged.has(`measurements[${i}]`) ? "rounded bg-amber-100 px-1" : ""}`} title={m.source}>
                {flagged.has(`measurements[${i}]`) && "⚠️ "}
                {m.name}: <b>{m.value}</b> {m.unit}
              </li>
            ))}
          </ul>
        </div>
      )}

      <Field label={t(lang, "delivery")} source={d.delivery_date.source} flagged={flagged.has("delivery_date")} problem={problem("delivery_date")} lang={lang}>
        {/* Changing the date re-runs the capacity check ("what if the 23rd?"). */}
        <input className={input} type="date" value={delivery} onChange={(e) => recheck(e.target.value)} />
      </Field>
      <Field label={t(lang, "trial")} source={d.trial_date.source} flagged={flagged.has("trial_date")} problem={problem("trial_date")} lang={lang}>
        <input className={input} type="date" value={trial} onChange={(e) => setTrial(e.target.value)} />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t(lang, "price")} source={d.price.source} flagged={flagged.has("price")} problem={problem("price")} lang={lang}>
          <input className={input} inputMode="numeric" value={price} onChange={(e) => setPrice(e.target.value)} />
        </Field>
        <Field label={t(lang, "advance")} source={d.advance_paid.source} flagged={flagged.has("advance_paid")} problem={problem("advance_paid")} lang={lang}>
          <input className={input} inputMode="numeric" value={advance} onChange={(e) => setAdvance(e.target.value)} />
        </Field>
      </div>
      {balance !== null && (
        <p className="text-right text-lg">
          {t(lang, "balance")} <b>{balance}</b>
        </p>
      )}

      {(d.questions_for_tailor?.length ?? 0) > 0 && (
        <div className="rounded-xl bg-amber-100 p-3">
          <p className="font-semibold">❓ {t(lang, "questions")}</p>
          <ul className="mt-1 list-disc pl-5">
            {d.questions_for_tailor.map((q, i) => (
              <li key={`q${i}`}>{q}</li>
            ))}
          </ul>
        </div>
      )}

      {sourceText && (
        <details className="rounded-xl bg-white p-3">
          <summary className="cursor-pointer font-medium">💬 {t(lang, "heard")}</summary>
          <p className="mt-2 whitespace-pre-wrap text-stone-700">{sourceText}</p>
        </details>
      )}

      <div className="sticky bottom-20 space-y-2 bg-orange-50/95 py-2">
        {/* Only offer a reply for a date the calendar says works: never promise an impossible date. */}
        {phone && delivery && verdict?.fits && verdict.requested_date === delivery && (
          <a
            href={waLink(phone, reply)}
            target="_blank"
            rel="noreferrer"
            className="block w-full rounded-xl bg-green-600 px-4 py-4 text-center text-xl font-bold text-white active:bg-green-700"
          >
            💬 {t(lang, "replyWhatsApp")}
          </a>
        )}
        <button
          type="button"
          disabled={saving || !items.length || !delivery}
          onClick={confirm}
          className="w-full rounded-xl bg-orange-900 px-4 py-4 text-xl font-bold text-white disabled:opacity-40 active:bg-orange-950"
        >
          ✔ {t(lang, verdict && verdict.fits === false ? "confirmAnyway" : "confirm")}
        </button>
      </div>
    </div>
  );
}
