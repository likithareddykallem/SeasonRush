import { useCallback, useEffect, useRef, useState } from "react";
import { api, type TodayResp } from "./api";
import { fmtDate, itemLabel, t, type Lang } from "./strings";
import { Card, Spinner } from "./ui";

const POLL_MS = 2000;
const MORNING_WAIT_MS = 90_000;

export function Today({ lang, onError }: { lang: Lang; onError: (e: unknown) => void }) {
  const [data, setData] = useState<TodayResp | null>(null);
  const [making, setMaking] = useState(false);
  const [done, setDone] = useState<Set<string>>(new Set());
  const audio = useRef<HTMLAudioElement>(null);

  const load = useCallback(() => api.today().then(setData).catch(onError), [onError]);
  useEffect(() => {
    load();
  }, [load]);

  async function makePlan() {
    const before = data?.morning?.generated_at;
    setMaking(true);
    try {
      await api.makeMorning();
      const start = Date.now();
      while (Date.now() - start < MORNING_WAIT_MS) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        const d = await api.today();
        if (d.morning && d.morning.generated_at !== before) {
          setData(d);
          break;
        }
      }
    } catch (e) {
      onError(e);
    } finally {
      setMaking(false);
    }
  }

  async function tick(key: string, orderId: string, itemType: string, hours: number) {
    const on = !done.has(key);
    setDone((s) => {
      const n = new Set(s);
      if (on) n.add(key);
      else n.delete(key);
      return n;
    });
    try {
      await api.progress(orderId, itemType, on ? hours : -hours);
    } catch (e) {
      onError(e);
    }
  }

  if (!data) return <Spinner />;
  const m = data.morning;
  // Two pieces of the same item for one customer: show "1/2", "2/2" so the rows aren't identical.
  const pieces: Record<string, number> = {};
  for (const i of data.items) pieces[`${i.order_id}|${i.item_type}`] = Math.max(pieces[`${i.order_id}|${i.item_type}`] ?? 0, i.piece);
  const pct = data.capacity ? Math.min(100, (100 * data.hours_planned) / data.capacity) : 0;

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold">{fmtDate(data.today, lang)}</h2>

      {/* Morning plan: Claude writes it, Polly speaks it (Hindi/English). */}
      <Card>
        {m ? (
          <>
            {m.audio_url ? (
              <>
                <button
                  type="button"
                  onClick={() => audio.current?.play()}
                  className="w-full rounded-xl bg-orange-900 px-4 py-5 text-xl font-bold text-white active:bg-orange-950"
                >
                  ▶ {t(lang, "playPlan")}
                </button>
                <audio ref={audio} src={m.audio_url} preload="none" className="mt-2 w-full" controls />
              </>
            ) : (
              m.lang === "te" && <p className="mb-2 text-sm text-stone-500">🔇 {t(lang, "noVoice")}</p>
            )}
            <p className="mt-3 text-lg leading-relaxed">{m.summary}</p>
            <button type="button" onClick={makePlan} disabled={making} className="mt-2 text-sm text-orange-900 underline disabled:opacity-40">
              ↻ {making ? t(lang, "makingPlan") : t(lang, "remakePlan")}
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={makePlan}
            disabled={making}
            className="w-full rounded-xl bg-orange-900 px-4 py-5 text-xl font-bold text-white disabled:opacity-60"
          >
            {making ? `⏳ ${t(lang, "makingPlan")}` : `☀️ ${t(lang, "makePlan")}`}
          </button>
        )}
      </Card>

      {data.at_risk.length > 0 && (
        <Card tone="red" title={`⚠️ ${t(lang, "atRisk")}`}>
          <p className="text-lg">{data.at_risk.map((a) => a.customer).join(", ")}</p>
        </Card>
      )}

      <Card
        title={
          <span className="flex items-baseline justify-between">
            🧵 {t(lang, "stitchToday")}
            <span className="text-sm font-normal text-stone-600">{t(lang, "hoursOf", { planned: data.hours_planned, cap: data.capacity })}</span>
          </span>
        }
      >
        <div className="mb-3 h-2 rounded-full bg-orange-100">
          <div className="h-2 rounded-full bg-orange-800" style={{ width: `${pct}%` }} />
        </div>
        {data.capacity === 0 ? (
          <p className="text-stone-500">{t(lang, "closedToday")}</p>
        ) : data.items.length === 0 ? (
          <p className="text-stone-500">{t(lang, "nothingToday")}</p>
        ) : (
          <ul className="divide-y divide-stone-100">
            {data.items.map((i) => {
              const key = `${i.order_id}|${i.item_type}|${i.piece}`;
              const isDone = done.has(key);
              return (
                <li key={key}>
                  <label className="flex min-h-14 cursor-pointer items-center gap-3 py-2">
                    <input
                      type="checkbox"
                      className="h-7 w-7 accent-green-700"
                      checked={isDone}
                      onChange={() => tick(key, i.order_id, i.item_type, i.hours)}
                    />
                    <span className={`flex-1 ${isDone ? "text-stone-400 line-through" : ""}`}>
                      <b>{i.customer}</b> · {itemLabel(i.item_type, lang)}
                      {pieces[`${i.order_id}|${i.item_type}`] > 1 && ` ${i.piece}/${pieces[`${i.order_id}|${i.item_type}`]}`}
                      <span className="block text-sm text-stone-500">
                        {i.hours} h · {t(lang, "due")} {fmtDate(i.delivery_date, lang)}
                        {i.finishes_today && ` · ✅ ${t(lang, "finishesToday")}`}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      {data.trials.length > 0 && (
        <Card title={`👗 ${t(lang, "trialsToday")}`}>
          <ul>{data.trials.map((o) => <li key={o.orderId} className="text-lg">{o.customer}</li>)}</ul>
        </Card>
      )}
      {data.deliveries.length > 0 && (
        <Card title={`📦 ${t(lang, "deliveriesToday")}`}>
          <ul>
            {data.deliveries.map((o) => (
              <li key={o.orderId} className="flex justify-between text-lg">
                <span>{o.customer}</span>
                {!!o.balance_due && <span className="font-semibold">₹{o.balance_due}</span>}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {data.money_week.total > 0 && (
        <Card title={`💰 ${t(lang, "moneyWeek")}: ₹${data.money_week.total.toLocaleString("en-IN")}`}>
          <ul className="text-stone-700">
            {data.money_week.orders.map((o) => (
              <li key={o.order_id} className="flex justify-between">
                <span>
                  {o.customer} · {fmtDate(o.delivery_date, lang)}
                </span>
                <span>₹{o.balance_due}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
