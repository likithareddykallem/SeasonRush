import { useEffect, useState } from "react";
import { api, type PulseDay, type Shop } from "./api";
import { fmtDate, itemLabel, t, type Key, type Lang } from "./strings";
import { Card, Spinner } from "./ui";

const COLORS: Record<PulseDay["status"], string> = {
  free: "bg-green-600 text-white",
  busy: "bg-yellow-300 text-stone-900",
  almost_full: "bg-orange-500 text-white",
  full: "bg-red-700 text-white",
  closed: "bg-stone-200 text-stone-400",
};

export function Pulse({ lang, shop, onError }: { lang: Lang; shop: Shop | null; onError: (e: unknown) => void }) {
  const [days, setDays] = useState<PulseDay[] | null>(null);
  const [sel, setSel] = useState<PulseDay | null>(null);

  useEffect(() => {
    api
      .pulse()
      .then((r) => setDays(r.days))
      .catch(onError);
  }, [onError]);

  if (!days) return <Spinner />;
  const lead = (new Date(`${days[0].day}T00:00:00`).getDay() + 6) % 7; // Monday-first grid
  const weekdays = Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(`${lang}-IN`, { weekday: "narrow" }).format(new Date(2026, 11, 14 + i)),
  );
  // "≈ 3 × Blouse": what the free hours mean in the shop's most common item.
  const unit = shop?.catalog?.blouse ? "blouse" : Object.keys(shop?.catalog ?? {})[0];
  const unitHours = unit ? shop!.catalog[unit] : 0;

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold">📅 {t(lang, "pulseTitle")}</h2>
      <p className="text-stone-700">{t(lang, "pulseHint")}</p>
      <div className="grid grid-cols-7 gap-1 text-center">
        {weekdays.map((w, i) => (
          <span key={i} className="text-xs font-semibold text-stone-500">
            {w}
          </span>
        ))}
        {Array.from({ length: lead }, (_, i) => (
          <span key={`pad${i}`} />
        ))}
        {days.map((d) => (
          <button
            key={d.day}
            type="button"
            onClick={() => setSel(d)}
            className={`relative aspect-square rounded-lg text-lg font-semibold ${COLORS[d.status]} ${sel?.day === d.day ? "ring-4 ring-orange-900" : ""}`}
            aria-label={`${fmtDate(d.day, lang)}: ${t(lang, `st_${d.status}` as Key)}`}
          >
            {Number(d.day.slice(8))}
            {d.deliveries.length > 0 && <span className="absolute bottom-0.5 left-0 right-0 text-[10px]">{"•".repeat(Math.min(d.deliveries.length, 4))}</span>}
            {d.late_risk && <span className="absolute right-0.5 top-0 text-xs">⚠️</span>}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2 text-xs">
        {(Object.keys(COLORS) as PulseDay["status"][]).map((s) => (
          <span key={s} className={`rounded px-2 py-1 ${COLORS[s]}`}>
            {t(lang, `st_${s}` as Key)}
          </span>
        ))}
      </div>
      {sel && (
        <Card title={fmtDate(sel.day, lang)}>
          {sel.status === "closed" ? (
            <p className="text-lg">{t(lang, "st_closed")}</p>
          ) : sel.promisable_hours >= 0.5 ? (
            <>
              <p className="text-lg">{t(lang, "canPromise", { date: fmtDate(sel.day, lang), h: sel.promisable_hours })}</p>
              {unit && unitHours > 0 && sel.promisable_hours >= unitHours && (
                <p className="mt-1 text-stone-600">
                  {t(lang, "aboutN", { n: Math.floor(sel.promisable_hours / unitHours), item: itemLabel(unit, lang) })}
                </p>
              )}
            </>
          ) : (
            <p className="text-lg font-semibold text-red-800">{t(lang, "cantPromise", { date: fmtDate(sel.day, lang) })}</p>
          )}
          {sel.deliveries.length > 0 && (
            <p className="mt-2 text-stone-700">
              📦 {t(lang, "deliveries")}: {sel.deliveries.map((x) => x.customer).join(", ")}
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
