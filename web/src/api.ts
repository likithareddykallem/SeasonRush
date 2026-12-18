// Thin client for the Season Rush HTTP API (PLAN.md §6).

export type Sourced<T> = { value: T | null; source: string | null };
export type DraftItem = { type: string; qty: number; notes: string; source: string };
export type Measurement = { item_index: number; name: string; value: number; unit: string; source: string };
export type Draft = {
  customer: { name: Sourced<string>; phone: Sourced<string>; language: string };
  items: DraftItem[];
  measurements: Measurement[];
  delivery_date: Sourced<string>;
  trial_date: Sourced<string>;
  price: Sourced<number>;
  advance_paid: Sourced<number>;
  uncertain_fields: string[];
  questions_for_tailor: string[];
  checks: { field: string; problem: string }[];
};
export type Verdict = {
  fits?: boolean;
  requested_date?: string;
  finish_by?: string;
  expected_finish?: string | null;
  suggested_date?: string | null;
  move_suggestion?: { order_id: string; customer: string; from: string; to: string } | null;
  booked_hours?: number;
  available_hours?: number;
  newly_late?: string[];
  newly_late_names?: string[];
  text?: string;
  missing: string[];
};
export type OrderItem = { type: string; qty: number; notes: string; hours_done?: number };
export type OrderRecord = {
  orderId: string;
  status: string;
  stage?: "queued" | "listening" | "reading" | "checking" | "ready" | "failed";
  kind?: "voice" | "photo" | "text";
  error?: string;
  transcript?: string;
  input_text?: string;
  draft?: Draft;
  verdict?: Verdict;
  customer?: string;
  phone?: string;
  language?: string;
  items?: OrderItem[];
  delivery_date?: string;
  trial_date?: string | null;
  price?: number | null;
  advance_paid?: number | null;
};
export type Shop = {
  name: string;
  language: string;
  hours_per_day: number;
  helpers: number;
  helper_hours: number;
  workdays: number[];
  buffer_days: number;
  catalog: Record<string, number>;
};
export type TodayItem = {
  order_id: string;
  customer: string;
  item_type: string;
  piece: number;
  hours: number;
  delivery_date: string;
  finishes_today: boolean;
};
export type Morning = { date: string; lang: string; summary: string; by: string; generated_at: string; audio_url?: string };
export type TodayResp = {
  today: string;
  capacity: number;
  hours_planned: number;
  items: TodayItem[];
  trials: (OrderRecord & { balance_due: number | null })[];
  deliveries: (OrderRecord & { balance_due: number | null })[];
  at_risk: { order_id: string; customer: string }[];
  money_week: { total: number; orders: { order_id: string; customer: string; delivery_date: string; balance_due: number }[] };
  morning: Morning | null;
};
export type PulseDay = {
  day: string;
  capacity: number;
  promisable_hours: number;
  status: "closed" | "free" | "busy" | "almost_full" | "full";
  deliveries: { order_id: string; customer: string }[];
  late_risk: boolean;
};
export type NotifyEvent = "trial" | "ready" | "delay";
export type ShopPatch = Partial<Omit<Shop, "catalog">> & { catalog?: Record<string, number>; preset?: "tailor" | "baker" };

export function waLink(phone: string | undefined, text: string): string {
  let digits = (phone || "").replace(/\D/g, "");
  if (digits.length === 10) digits = `91${digits}`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

export type Edits = {
  customer?: string;
  phone?: string;
  language?: string;
  items?: { type: string; qty: number; notes: string }[];
  delivery_date?: string;
  trial_date?: string | null;
  price?: number | null;
  advance_paid?: number | null;
};

// Written by the CDK deploy next to index.html, so the built app needs no rebuild per stack.
const runtimeConfig: { apiUrl?: string } = {};
export async function loadRuntimeConfig(): Promise<void> {
  try {
    const r = await fetch("/config.json", { cache: "no-store" });
    if (r.ok) Object.assign(runtimeConfig, await r.json());
  } catch {
    /* dev server: no config.json */
  }
}

export const settings = {
  get apiUrl(): string {
    return (
      localStorage.getItem("sr.api") ||
      runtimeConfig.apiUrl ||
      import.meta.env.VITE_API_URL ||
      "http://localhost:8787"
    ).replace(/\/$/, "");
  },
  set apiUrl(v: string) {
    localStorage.setItem("sr.api", v.trim());
  },
  get pin(): string {
    return localStorage.getItem("sr.pin") || "";
  },
  set pin(v: string) {
    localStorage.setItem("sr.pin", v.trim());
  },
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(settings.apiUrl + path, {
      method,
      headers: { "content-type": "application/json", "x-pin": settings.pin },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data.error || res.statusText);
  return data as T;
}

const EXT_TYPES: Record<string, string> = {
  opus: "audio/ogg",
  ogg: "audio/ogg",
  oga: "audio/ogg",
  m4a: "audio/mp4",
  mp4: "audio/mp4",
  mp3: "audio/mpeg",
  wav: "audio/wav",
  amr: "audio/amr",
  webm: "audio/webm",
  flac: "audio/flac",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
  txt: "text/plain",
};
const TYPE_EXT: Record<string, string> = {
  "audio/ogg": "ogg",
  "audio/opus": "ogg",
  "audio/mp4": "m4a",
  "audio/mpeg": "mp3",
  "audio/webm": "webm",
  "audio/wav": "wav",
  "audio/amr": "amr",
  "image/jpeg": "jpg",
  "image/png": "png",
  "image/webp": "webp",
  "text/plain": "txt",
};

/** WhatsApp sometimes shares files without a type or without an extension: fix both. */
export function normaliseFile(blob: Blob, name: string): { filename: string; contentType: string } {
  let filename = name || "shared";
  let ext = filename.includes(".") ? filename.split(".").pop()!.toLowerCase() : "";
  const baseType = (blob.type || "").split(";")[0].trim().toLowerCase();
  if (!ext || !EXT_TYPES[ext]) {
    ext = TYPE_EXT[baseType] || ext;
    filename = `${filename.replace(/\.[^.]*$/, "")}.${ext || "bin"}`;
  }
  return { filename, contentType: EXT_TYPES[ext] || baseType || "application/octet-stream" };
}

export const api = {
  shop: () => call<{ shop: Shop; today: string }>("GET", "/shop"),
  orders: () => call<{ orders: OrderRecord[]; today: string }>("GET", "/orders"),
  order: (id: string) => call<{ order: OrderRecord; today: string }>("GET", `/orders/${encodeURIComponent(id)}`),
  confirm: (id: string, edits: Edits) =>
    call<{ order: OrderRecord }>("POST", `/orders/${encodeURIComponent(id)}/confirm`, edits),
  check: (orderId: string, delivery_date: string) =>
    call<{ verdict: Verdict }>("POST", "/check", { orderId, delivery_date }),
  today: () => call<TodayResp>("GET", "/today"),
  makeMorning: () => call<{ started: boolean }>("POST", "/morning"),
  pulse: () => call<{ today: string; days: PulseDay[] }>("GET", "/pulse"),
  saveShop: (patch: ShopPatch) => call<{ shop: Shop }>("PUT", "/shop", patch),
  notify: (id: string, event: NotifyEvent, new_date?: string) =>
    call<{ text: string; link: string; by: string; order: OrderRecord }>("POST", `/orders/${encodeURIComponent(id)}/notify`, {
      event,
      new_date,
    }),
  setStatus: (id: string, status: string) =>
    call<{ order: OrderRecord }>("POST", `/orders/${encodeURIComponent(id)}/status`, { status }),
  progress: (id: string, item_type: string, delta_hours: number) =>
    call<{ order: OrderRecord; line_done: boolean }>("POST", `/orders/${encodeURIComponent(id)}/progress`, {
      item_type,
      delta_hours,
    }),
  ingestText: (text: string) => call<{ orderId: string }>("POST", "/ingest", { text }),

  async ingestFile(blob: Blob, name: string): Promise<{ orderId: string }> {
    const { filename, contentType } = normaliseFile(blob, name);
    const up = await call<{ key: string; url: string }>("POST", "/uploads", { filename, contentType });
    let put: Response;
    try {
      put = await fetch(up.url, { method: "PUT", headers: { "content-type": contentType }, body: blob });
    } catch {
      throw new ApiError(0, "network");
    }
    if (!put.ok) throw new ApiError(put.status, "upload failed");
    return call<{ orderId: string }>("POST", "/ingest", { key: up.key });
  },
};
