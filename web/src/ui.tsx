import type { ReactNode } from "react";

export function Spinner() {
  return <div className="mx-auto my-8 h-10 w-10 animate-spin rounded-full border-4 border-orange-200 border-t-orange-800" />;
}

export function Card({ title, children, tone = "white" }: { title?: ReactNode; children: ReactNode; tone?: "white" | "amber" | "red" }) {
  const bg = { white: "bg-white", amber: "bg-amber-50 border-2 border-amber-300", red: "bg-red-50 border-2 border-red-300" }[tone];
  return (
    <section className={`rounded-2xl p-4 shadow-sm ${bg}`}>
      {title && <h3 className="mb-2 text-lg font-bold">{title}</h3>}
      {children}
    </section>
  );
}
