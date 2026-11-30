import { useRef, type PointerEvent } from "react";
import { useTranslation } from "react-i18next";

/** Zone de signature manuscrite (doigt ou stylet). `onChange` reçoit l'image en data URL PNG. */
export function Signature({ onChange }: { onChange: (dataUrl: string | null) => void }) {
  const { t } = useTranslation();
  const toile = useRef<HTMLCanvasElement>(null);
  const trace = useRef(false);

  function position(e: PointerEvent<HTMLCanvasElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    return [((e.clientX - r.left) * e.currentTarget.width) / r.width, ((e.clientY - r.top) * e.currentTarget.height) / r.height];
  }

  function debut(e: PointerEvent<HTMLCanvasElement>) {
    const ctx = e.currentTarget.getContext("2d");
    if (!ctx) return;
    trace.current = true;
    e.currentTarget.setPointerCapture(e.pointerId);
    const [x, y] = position(e);
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    ctx.strokeStyle = "#1d1b16";
    ctx.beginPath();
    ctx.moveTo(x, y);
  }

  function deplacer(e: PointerEvent<HTMLCanvasElement>) {
    if (!trace.current) return;
    const ctx = e.currentTarget.getContext("2d");
    const [x, y] = position(e);
    ctx?.lineTo(x, y);
    ctx?.stroke();
  }

  function fin(e: PointerEvent<HTMLCanvasElement>) {
    if (!trace.current) return;
    trace.current = false;
    onChange(e.currentTarget.toDataURL("image/png"));
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="font-semibold">{t("transports.signer_ici")}</span>
      <canvas
        ref={toile}
        width={600}
        height={200}
        aria-label={t("transports.signer_ici")}
        className="h-36 w-full touch-none rounded-xl border-2 border-dashed border-encre/40 bg-white"
        onPointerDown={debut}
        onPointerMove={deplacer}
        onPointerUp={fin}
        onPointerLeave={fin}
      />
      <button
        type="button"
        className="self-start text-foret underline"
        onClick={() => {
          const c = toile.current;
          c?.getContext("2d")?.clearRect(0, 0, c.width, c.height);
          onChange(null);
        }}
      >
        {t("transports.effacer_signature")}
      </button>
    </div>
  );
}
