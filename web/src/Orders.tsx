import { useEffect, useState } from "react";
import { api, type OrderRecord } from "./api";
import { fmtDate, itemLabel, t, type Lang } from "./strings";

const STATUS_COLOR: Record<string, string> = {
  confirmed: "border-l-stone-400",
  in_progress: "border-l-blue-600",
  trial: "border-l-purple-600",
  ready: "border-l-green-600",
};

export function Orders({ lang, onError }: { lang: Lang; onError: (e: unknown) => void }) {
  const [orders, setOrders] = useState<OrderRecord[] | null>(null);
  const [today, setToday] = useState("");

  useEffect(() => {
    api
      .orders()
      .then((r) => {
        setOrders(r.orders);
        setToday(r.today);
      })
      .catch(onError);
  }, [onError]);

  if (!orders) return <div className="mx-auto mt-10 h-10 w-10 animate-spin rounded-full border-4 border-orange-200 border-t-orange-800" />;
  if (!orders.length) return <p className="mt-10 text-center text-xl text-stone-500">{t(lang, "noOrders")}</p>;

  return (
    <div className="space-y-2">
      <h2 className="text-2xl font-bold">{t(lang, "ordersTitle")}</h2>
      {orders.map((o) => {
        const overdue = !!o.delivery_date && o.delivery_date < today;
        return (
          <div key={o.orderId} className={`rounded-xl border-l-8 bg-white p-3 shadow-sm ${STATUS_COLOR[o.status] ?? ""}`}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-lg font-semibold">{o.customer}</span>
              <span className={`whitespace-nowrap ${overdue ? "font-bold text-red-700" : "text-stone-700"}`}>
                {t(lang, "due")} {fmtDate(o.delivery_date, lang)}
              </span>
            </div>
            <p className="text-stone-600">
              {(o.items ?? []).map((i) => `${i.qty} × ${itemLabel(i.type, lang)}`).join(", ")}
            </p>
          </div>
        );
      })}
    </div>
  );
}
