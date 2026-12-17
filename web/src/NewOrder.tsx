import { useEffect, useRef, useState } from "react";
import { api, type OrderRecord, type Shop } from "./api";
import { DraftCard } from "./DraftCard";
import { t, type Key, type Lang } from "./strings";

export type Incoming = { file?: Blob; filename?: string; text?: string };
type Props = { lang: Lang; shop: Shop | null; incoming: Incoming | null; onConsumed: () => void; onError: (e: unknown) => void };
type Phase = "idle" | "typing" | "recording" | "uploading" | "working" | "draft" | "failed" | "saved";

const POLL_MS = 1500;
const POLL_LIMIT_MS = 6 * 60 * 1000;
const STEPS: OrderRecord["stage"][] = ["listening", "reading", "checking"];

function Progress({ rec, uploading, lang }: { rec: OrderRecord | null; uploading: boolean; lang: Lang }) {
  const stage = uploading ? "uploading" : rec?.stage || "queued";
  const steps = rec?.kind === "voice" ? STEPS : STEPS.slice(1);
  const at = steps.indexOf(stage as OrderRecord["stage"]);
  return (
    <div className="rounded-2xl bg-white p-6 text-center shadow">
      <div className="mx-auto mb-4 h-14 w-14 animate-spin rounded-full border-4 border-orange-200 border-t-orange-800" />
      <p className="text-2xl font-semibold" aria-live="polite">
        {t(lang, `stage_${stage}` as Key)}
      </p>
      <div className="mt-4 flex justify-center gap-2">
        {steps.map((s, i) => (
          <span key={s} className={`h-2 w-10 rounded-full ${i <= at ? "bg-orange-800" : "bg-orange-200"}`} />
        ))}
      </div>
    </div>
  );
}

export function NewOrder({ lang, shop, incoming, onConsumed, onError }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [text, setText] = useState("");
  const [rec, setRec] = useState<OrderRecord | null>(null);
  const [orderId, setOrderId] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);
  const handled = useRef<Incoming | null>(null);

  async function start(fn: () => Promise<{ orderId: string }>) {
    setRec(null);
    setPhase("uploading");
    try {
      const { orderId } = await fn();
      setOrderId(orderId);
      setPhase("working");
    } catch (e) {
      setPhase("idle");
      onError(e);
    }
  }

  // Something shared from WhatsApp (or another app) arrived: start right away.
  useEffect(() => {
    if (!incoming || handled.current === incoming) return; // effects run twice in dev
    handled.current = incoming;
    onConsumed();
    if (incoming.file) start(() => api.ingestFile(incoming.file!, incoming.filename || "shared"));
    else if (incoming.text) start(() => api.ingestText(incoming.text!));
  }, [incoming]);

  // Poll the draft until the pipeline finishes.
  useEffect(() => {
    if (phase !== "working" || !orderId) return;
    const started = Date.now();
    let stop = false;
    const tick = async () => {
      if (stop) return;
      try {
        const { order } = await api.order(orderId);
        setRec(order);
        if (order.stage === "ready") return setPhase("draft");
        if (order.stage === "failed") return setPhase("failed");
      } catch (e) {
        if (Date.now() - started > POLL_LIMIT_MS) {
          setPhase("failed");
          return onError(e);
        }
      }
      if (Date.now() - started > POLL_LIMIT_MS) return setPhase("failed");
      setTimeout(tick, POLL_MS);
    };
    tick();
    return () => {
      stop = true;
    };
  }, [phase, orderId, onError]);

  async function startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const r = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        // Chrome records webm, iPhone Safari records mp4: the file extension comes from the type.
        const blob = new Blob(chunks.current, { type: (r.mimeType || "audio/webm").split(";")[0] });
        start(() => api.ingestFile(blob, "recording"));
      };
      r.start();
      recorder.current = r;
      setPhase("recording");
    } catch {
      onError(new Error(t(lang, "micDenied")));
    }
  }

  const big = "w-full rounded-2xl px-4 py-5 text-xl font-bold shadow active:scale-[0.99]";

  if (phase === "uploading" || phase === "working") return <Progress rec={rec} uploading={phase === "uploading"} lang={lang} />;

  if (phase === "draft" && rec)
    return <DraftCard rec={rec} shop={shop} lang={lang} onSaved={() => setPhase("saved")} onError={onError} />;

  if (phase === "saved")
    return (
      <div className="space-y-4 text-center">
        <p className="rounded-2xl bg-green-700 p-6 text-2xl font-bold text-white">{t(lang, "saved")}</p>
        <button type="button" className={`${big} bg-orange-900 text-white`} onClick={() => setPhase("idle")}>
          ＋ {t(lang, "newAnother")}
        </button>
      </div>
    );

  return (
    <div className="space-y-4">
      {phase === "failed" && (
        <div className="rounded-2xl bg-red-100 p-4 text-red-900" role="alert">
          <p className="text-xl font-bold">{t(lang, "failed")}</p>
          {rec?.error && <p className="mt-1 text-sm">{rec.error}</p>}
        </div>
      )}
      <p className="text-lg text-stone-700">📲 {t(lang, "newHint")}</p>

      {phase === "recording" ? (
        <button type="button" className={`${big} animate-pulse bg-red-700 text-white`} onClick={() => recorder.current?.stop()}>
          ⏹ {t(lang, "stop")}
        </button>
      ) : (
        <button type="button" className={`${big} bg-orange-900 text-white`} onClick={startRecording}>
          🎙️ {t(lang, "record")}
        </button>
      )}

      <button type="button" className={`${big} bg-white text-orange-900`} onClick={() => fileInput.current?.click()}>
        📎 {t(lang, "pickFile")}
      </button>
      <input
        ref={fileInput}
        type="file"
        hidden
        accept="audio/*,image/*,.opus,.ogg,.m4a"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) start(() => api.ingestFile(f, f.name));
        }}
      />

      {phase === "typing" ? (
        <div className="space-y-2">
          <textarea
            className="h-40 w-full rounded-2xl border border-stone-300 p-3 text-lg"
            value={text}
            onChange={(e) => setText(e.target.value)}
            autoFocus
          />
          <div className="flex gap-2">
            <button type="button" className={`${big} bg-stone-200`} onClick={() => setPhase("idle")}>
              {t(lang, "cancel")}
            </button>
            <button
              type="button"
              className={`${big} bg-orange-900 text-white disabled:opacity-40`}
              disabled={!text.trim()}
              onClick={() => start(() => api.ingestText(text.trim()))}
            >
              {t(lang, "send")}
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className={`${big} bg-white text-orange-900`} onClick={() => setPhase("typing")}>
          ⌨️ {t(lang, "typeIt")}
        </button>
      )}
    </div>
  );
}
