import { useEffect, useState } from "react";
import { api, settings, type Shop } from "./api";
import { itemLabel, LANGS, t, type Lang } from "./strings";
import { Card } from "./ui";

type Props = { lang: Lang; setLang: (l: Lang) => void; shop: Shop | null; onSaved: (shop?: Shop) => void; onError: (e: unknown) => void };

const field = "mt-1 w-full rounded-lg border border-stone-300 px-3 py-3 text-lg";

function Num({ label, value, onChange, step = 0.5 }: { label: string; value: number; onChange: (v: number) => void; step?: number }) {
  return (
    <label className="block">
      <span className="font-medium">{label}</span>
      <input className={field} type="number" inputMode="decimal" step={step} min={0} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

export function Settings({ lang, setLang, shop, onSaved, onError }: Props) {
  const [url, setUrl] = useState(settings.apiUrl);
  const [pin, setPin] = useState(settings.pin);
  const [form, setForm] = useState<Shop | null>(shop);
  const [saved, setSaved] = useState<"app" | "shop" | null>(null);
  useEffect(() => setForm(shop), [shop]);

  const set = <K extends keyof Shop>(k: K, v: Shop[K]) => setForm((f) => (f ? { ...f, [k]: v } : f));
  const weekdays = Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(`${lang}-IN`, { weekday: "short" }).format(new Date(2026, 11, 14 + i)),
  );

  /** The morning plan is written and spoken in the shop's language, so it follows this choice. */
  async function pickLang(l: Lang) {
    setLang(l);
    if (!form) return;
    try {
      await api.saveShop({ language: l });
      set("language", l);
    } catch (e) {
      onError(e);
    }
  }

  async function saveShop(preset?: "tailor" | "baker") {
    if (!form) return;
    try {
      const { shop: s } = await api.saveShop({
        name: form.name,
        language: form.language,
        hours_per_day: form.hours_per_day,
        helpers: form.helpers,
        helper_hours: form.helper_hours,
        buffer_days: form.buffer_days,
        workdays: form.workdays,
        ...(preset ? { preset } : { catalog: form.catalog }),
      });
      setForm(s);
      setSaved("shop");
      onSaved(s);
    } catch (e) {
      onError(e);
    }
  }

  return (
    <div className="space-y-5">
      <h2 className="text-2xl font-bold">{t(lang, "settingsTitle")}</h2>
      <Card title={t(lang, "language")}>
        <div className="grid grid-cols-3 gap-2">
          {LANGS.map((l) => (
            <button
              key={l.id}
              type="button"
              onClick={() => pickLang(l.id)}
              className={`rounded-xl px-2 py-4 text-lg font-semibold ${lang === l.id ? "bg-orange-900 text-white" : "bg-stone-100"}`}
            >
              {l.name}
            </button>
          ))}
        </div>
      </Card>

      {form && (
        <Card title={`🏪 ${t(lang, "shopSettings")}`}>
          <div className="space-y-3">
            <label className="block">
              <span className="font-medium">{t(lang, "shopName")}</span>
              <input className={field} value={form.name} onChange={(e) => set("name", e.target.value)} />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <Num label={t(lang, "hoursPerDay")} value={form.hours_per_day} onChange={(v) => set("hours_per_day", v)} />
              <Num label={t(lang, "helpersLabel")} value={form.helpers} step={1} onChange={(v) => set("helpers", v)} />
              <Num label={t(lang, "helperHours")} value={form.helper_hours} onChange={(v) => set("helper_hours", v)} />
              <Num label={t(lang, "bufferDays")} value={form.buffer_days} step={1} onChange={(v) => set("buffer_days", v)} />
            </div>
            <div>
              <span className="font-medium">{t(lang, "workdays")}</span>
              <div className="mt-1 grid grid-cols-7 gap-1">
                {weekdays.map((w, i) => {
                  const on = form.workdays.includes(i);
                  return (
                    <button
                      key={i}
                      type="button"
                      onClick={() => set("workdays", on ? form.workdays.filter((d) => d !== i) : [...form.workdays, i].sort())}
                      className={`rounded-lg py-3 text-sm font-semibold ${on ? "bg-orange-900 text-white" : "bg-stone-100 text-stone-400"}`}
                    >
                      {w}
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <span className="font-medium">{t(lang, "itemHours")}</span>
              <div className="mt-1 divide-y divide-stone-100">
                {Object.entries(form.catalog).map(([k, v]) => (
                  <label key={k} className="flex items-center justify-between gap-2 py-1">
                    <span>{itemLabel(k, lang)}</span>
                    <input
                      className="w-24 rounded-lg border border-stone-300 px-2 py-2 text-right text-lg"
                      type="number"
                      inputMode="decimal"
                      step={0.25}
                      min={0.25}
                      value={v}
                      onChange={(e) => set("catalog", { ...form.catalog, [k]: Number(e.target.value) })}
                    />
                  </label>
                ))}
              </div>
            </div>
            <div>
              <span className="font-medium">{t(lang, "presets")}</span>
              <div className="mt-1 grid grid-cols-2 gap-2">
                <button type="button" className="rounded-xl bg-stone-100 px-2 py-3 font-semibold" onClick={() => saveShop("tailor")}>
                  🧵 {t(lang, "presetTailor")}
                </button>
                <button type="button" className="rounded-xl bg-stone-100 px-2 py-3 font-semibold" onClick={() => saveShop("baker")}>
                  🎂 {t(lang, "presetBaker")}
                </button>
              </div>
            </div>
            <button type="button" className="w-full rounded-xl bg-orange-900 px-4 py-4 text-xl font-bold text-white" onClick={() => saveShop()}>
              {saved === "shop" ? `✓ ${t(lang, "savedSettings")}` : t(lang, "saveShop")}
            </button>
          </div>
        </Card>
      )}

      <Card title={`📱 ${t(lang, "appSettings")}`}>
        <label className="block">
          <span className="font-medium">{t(lang, "apiUrl")}</span>
          <input className={field} value={url} onChange={(e) => setUrl(e.target.value)} inputMode="url" autoCapitalize="off" />
        </label>
        <label className="mt-3 block">
          <span className="font-medium">{t(lang, "pin")}</span>
          <input className={field} value={pin} onChange={(e) => setPin(e.target.value)} inputMode="numeric" type="password" />
        </label>
        <button
          type="button"
          className="mt-3 w-full rounded-xl bg-orange-900 px-4 py-4 text-xl font-bold text-white"
          onClick={() => {
            settings.apiUrl = url;
            settings.pin = pin;
            setSaved("app");
            onSaved();
          }}
        >
          {saved === "app" ? `✓ ${t(lang, "savedSettings")}` : t(lang, "save")}
        </button>
      </Card>
    </div>
  );
}
