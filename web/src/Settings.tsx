import { useState } from "react";
import { settings, type Shop } from "./api";
import { LANGS, t, type Lang } from "./strings";

type Props = { lang: Lang; setLang: (l: Lang) => void; shop: Shop | null; onSaved: () => void };

export function Settings({ lang, setLang, shop, onSaved }: Props) {
  const [url, setUrl] = useState(settings.apiUrl);
  const [pin, setPin] = useState(settings.pin);
  const [done, setDone] = useState(false);
  const field = "mt-1 w-full rounded-lg border border-stone-300 px-3 py-3 text-lg";

  return (
    <div className="space-y-5">
      <h2 className="text-2xl font-bold">{t(lang, "settingsTitle")}</h2>
      <div>
        <p className="font-medium">{t(lang, "language")}</p>
        <div className="mt-1 grid grid-cols-3 gap-2">
          {LANGS.map((l) => (
            <button
              key={l.id}
              type="button"
              onClick={() => setLang(l.id)}
              className={`rounded-xl px-2 py-4 text-lg font-semibold ${lang === l.id ? "bg-orange-900 text-white" : "bg-white"}`}
            >
              {l.name}
            </button>
          ))}
        </div>
      </div>
      {shop && (
        <div className="rounded-xl bg-white p-3">
          <p className="text-lg font-semibold">{shop.name}</p>
          <p className="text-stone-600">
            {t(lang, "shopHours", { hours: shop.hours_per_day, helpers: shop.helpers, buffer: shop.buffer_days })}
          </p>
        </div>
      )}
      <label className="block">
        <span className="font-medium">{t(lang, "apiUrl")}</span>
        <input className={field} value={url} onChange={(e) => setUrl(e.target.value)} inputMode="url" autoCapitalize="off" />
      </label>
      <label className="block">
        <span className="font-medium">{t(lang, "pin")}</span>
        <input className={field} value={pin} onChange={(e) => setPin(e.target.value)} inputMode="numeric" type="password" />
      </label>
      <button
        type="button"
        className="w-full rounded-xl bg-orange-900 px-4 py-4 text-xl font-bold text-white"
        onClick={() => {
          settings.apiUrl = url;
          settings.pin = pin;
          setDone(true);
          onSaved();
        }}
      >
        {done ? `✓ ${t(lang, "savedSettings")}` : t(lang, "save")}
      </button>
    </div>
  );
}
