import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Shop } from "./api";
import { NewOrder, type Incoming } from "./NewOrder";
import { Orders } from "./Orders";
import { Pulse } from "./Pulse";
import { Settings } from "./Settings";
import { Today } from "./Today";
import { t, type Lang } from "./strings";

type Tab = "today" | "new" | "orders" | "pulse" | "settings";

/** Pick up a file/text that the service worker parked after a WhatsApp share. */
async function takeShared(): Promise<Incoming | null> {
  if (!("caches" in window)) return null;
  const cache = await caches.open("sr-share");
  const [file, text] = await Promise.all([cache.match("/shared/file"), cache.match("/shared/text")]);
  await Promise.all([cache.delete("/shared/file"), cache.delete("/shared/text")]);
  if (file) {
    return { file: await file.blob(), filename: decodeURIComponent(file.headers.get("x-filename") || "shared") };
  }
  if (text) return { text: await text.text() };
  return null;
}

export default function App() {
  const [lang, setLangState] = useState<Lang>((localStorage.getItem("sr.lang") as Lang) || "te");
  const [tab, setTab] = useState<Tab>("today");
  const [shop, setShop] = useState<Shop | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [incoming, setIncoming] = useState<Incoming | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const setLang = (l: Lang) => {
    localStorage.setItem("sr.lang", l);
    document.documentElement.lang = l;
    setLangState(l);
  };

  const onError = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 0) setError(t(lang, "networkError"));
      else if (e instanceof ApiError && e.status === 401) setError(t(lang, "pinError"));
      else setError(e instanceof Error ? e.message : String(e));
    },
    [lang],
  );

  const loadShop = useCallback(() => {
    api
      .shop()
      .then((r) => setShop(r.shop))
      .catch(onError);
  }, [onError]);

  useEffect(() => {
    document.documentElement.lang = lang;
    loadShop();
    if (new URLSearchParams(location.search).has("shared")) {
      history.replaceState(null, "", "/");
      takeShared().then((s) => {
        if (s) {
          setTab("new");
          setIncoming(s);
          setToast(t(lang, "sharedReceived"));
          setTimeout(() => setToast(null), 2500);
        }
      });
    }
  }, []);

  const tabs: { id: Tab; icon: string; label: string }[] = [
    { id: "today", icon: "☀️", label: t(lang, "tabToday") },
    { id: "orders", icon: "📋", label: t(lang, "tabOrders") },
    { id: "new", icon: "＋", label: t(lang, "tabNew") },
    { id: "pulse", icon: "📅", label: t(lang, "tabPulse") },
    { id: "settings", icon: "⚙️", label: t(lang, "tabSettings") },
  ];

  return (
    <div className="mx-auto flex min-h-dvh max-w-lg flex-col">
      <header className="flex items-center justify-between bg-orange-900 px-4 py-3 text-white">
        <h1 className="text-xl font-bold">🧵 Season Rush</h1>
        <span className="text-sm opacity-80">{shop?.name}</span>
      </header>

      {toast && <div className="bg-green-700 px-4 py-2 text-center text-white">{toast}</div>}
      {error && (
        <button type="button" className="bg-red-700 px-4 py-3 text-left text-white" onClick={() => setError(null)}>
          ⚠️ {error} <span className="float-right">✕</span>
        </button>
      )}

      <main className="flex-1 px-4 pb-28 pt-4">
        {tab === "new" && (
          <NewOrder lang={lang} shop={shop} incoming={incoming} onConsumed={() => setIncoming(null)} onError={onError} />
        )}
        {tab === "today" && <Today lang={lang} onError={onError} />}
        {tab === "orders" && <Orders lang={lang} onError={onError} />}
        {tab === "pulse" && <Pulse lang={lang} shop={shop} onError={onError} />}
        {tab === "settings" && (
          <Settings
            lang={lang}
            setLang={setLang}
            shop={shop}
            onError={onError}
            onSaved={(s) => {
              setError(null);
              if (s) setShop(s);
              else loadShop();
            }}
          />
        )}
      </main>

      <nav className="fixed inset-x-0 bottom-0 mx-auto grid max-w-lg grid-cols-5 border-t border-stone-200 bg-white pb-[env(safe-area-inset-bottom)]">
        {tabs.map((x) => (
          <button
            key={x.id}
            type="button"
            onClick={() => setTab(x.id)}
            className={`flex flex-col items-center py-2 text-xs ${tab === x.id ? "font-bold text-orange-900" : "text-stone-500"}`}
          >
            <span className="text-2xl">{x.icon}</span>
            {x.label}
          </button>
        ))}
      </nav>
    </div>
  );
}
