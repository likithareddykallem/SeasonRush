import { useCallback, useEffect, useState } from "react";
import { api, waLink, type NotifyEvent, type OrderRecord } from "./api";
import { fmtDate, itemLabel, t, type Key, type Lang } from "./strings";
import { Spinner } from "./ui";

const STATUS_COLOR: Record<string, string> = {
  confirmed: "border-l-stone-400",
  in_progress: "border-l-blue-600",
  trial: "border-l-purple-600",
  ready: "border-l-green-600",
};
const NEXT_STATUSES = ["in_progress", "trial", "ready", "delivered"] as const;

function NotifySheet({ order, lang, onClose, onError, onChanged }: {
  order: OrderRecord;
  lang: Lang;
  onClose: () => void;
  onError: (e: unknown) => void;
  onChanged: () => void;
}) {
  const [event, setEvent] = useState<NotifyEvent | null>(null);
  const [newDate, setNewDate] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function write(ev: NotifyEvent) {
    setEvent(ev);
    if (ev === "delay" && !newDate) return; // ask for the date first
    setBusy(true);
    try {
      const r = await api.notify(order.orderId, ev, ev === "delay" ? newDate : undefined);
      setText(r.text);
      if (ev === "delay") onChanged();
    } catch (e) {
      onError(e);
    } finally {
      setBusy(false);
    }
  }

  const btn = "flex-1 rounded-xl bg-white px-2 py-3 font-semibold text-orange-900 shadow active:bg-orange-100";
  return (
    <div className="mt-3 space-y-2 rounded-xl bg-orange-50 p-3">
      <div className="flex gap-2">
        <button type="button" className={btn} onClick={() => write("trial")}>👗 {t(lang, "notifyTrial")}</button>
        <button type="button" className={btn} onClick={() => write("ready")}>✅ {t(lang, "notifyReady")}</button>
        <button type="button" className={btn} onClick={() => setEvent("delay")}>⏰ {t(lang, "notifyDelay")}</button>
      </div>
      {event === "delay" && !text && (
        <div className="flex gap-2">
          <input type="date" className="flex-1 rounded-lg border border-stone-300 px-3 py-3" value={newDate} onChange={(e) => setNewDate(e.target.value)} aria-label={t(lang, "newDate")} />
          <button type="button" disabled={!newDate} className="rounded-lg bg-orange-900 px-4 font-bold text-white disabled:opacity-40" onClick={() => write("delay")}>
            ✓
          </button>
        </div>
      )}
      {busy && <p className="text-center text-stone-600">✍️ {t(lang, "writing")}</p>}
      {text && (
        <>
          <textarea className="h-32 w-full rounded-lg border border-stone-300 p-2 text-lg" value={text} onChange={(e) => setText(e.target.value)} />
          {!order.phone && <p className="text-sm text-stone-600">{t(lang, "noPhone")}</p>}
          <a
            href={waLink(order.phone, text)}
            target="_blank"
            rel="noreferrer"
            onClick={onClose}
            className="block rounded-xl bg-green-600 px-4 py-4 text-center text-xl font-bold text-white"
          >
            💬 {t(lang, "openWhatsApp")}
          </a>
        </>
      )}
    </div>
  );
}

export function Orders({ lang, onError }: { lang: Lang; onError: (e: unknown) => void }) {
  const [orders, setOrders] = useState<OrderRecord[] | null>(null);
  const [today, setToday] = useState("");
  const [open, setOpen] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api
        .orders()
        .then((r) => {
          setOrders(r.orders);
          setToday(r.today);
        })
        .catch(onError),
    [onError],
  );
  useEffect(() => {
    load();
  }, [load]);

  async function setStatus(id: string, status: string) {
    try {
      await api.setStatus(id, status);
      await load();
    } catch (e) {
      onError(e);
    }
  }

  if (!orders) return <Spinner />;
  if (!orders.length) return <p className="mt-10 text-center text-xl text-stone-500">{t(lang, "noOrders")}</p>;

  return (
    <div className="space-y-2">
      <h2 className="text-2xl font-bold">{t(lang, "ordersTitle")}</h2>
      {orders.map((o) => {
        const overdue = !!o.delivery_date && o.delivery_date < today;
        const isOpen = open === o.orderId;
        const balance = o.price != null ? Math.max(o.price - (o.advance_paid ?? 0), 0) : null;
        return (
          <div key={o.orderId} className={`rounded-xl border-l-8 bg-white p-3 shadow-sm ${STATUS_COLOR[o.status] ?? ""}`}>
            <button type="button" className="w-full text-left" onClick={() => setOpen(isOpen ? null : o.orderId)}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-lg font-semibold">{o.customer}</span>
                <span className={`whitespace-nowrap ${overdue ? "font-bold text-red-700" : "text-stone-700"}`}>
                  {t(lang, "due")} {fmtDate(o.delivery_date, lang)}
                </span>
              </div>
              <p className="text-stone-600">
                {(o.items ?? []).map((i) => `${i.qty} × ${itemLabel(i.type, lang)}`).join(", ")}
                <span className="float-right text-sm">{t(lang, `s_${o.status}` as Key)}</span>
              </p>
              {!!balance && <p className="text-sm text-stone-500">{t(lang, "balance")} {balance}</p>}
            </button>
            {isOpen && (
              <>
                <p className="mt-3 text-sm font-medium text-stone-600">{t(lang, "markAs")}</p>
                <div className="mt-1 grid grid-cols-4 gap-1">
                  {NEXT_STATUSES.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setStatus(o.orderId, s)}
                      className={`rounded-lg px-1 py-3 text-sm font-semibold ${o.status === s ? "bg-orange-900 text-white" : "bg-stone-100"}`}
                    >
                      {t(lang, `s_${s}` as Key)}
                    </button>
                  ))}
                </div>
                <NotifySheet order={o} lang={lang} onClose={() => setOpen(null)} onError={onError} onChanged={load} />
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
