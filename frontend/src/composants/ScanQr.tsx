import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Bouton } from "./Bouton";

const MOTIF_CODE = /TB-[A-Z]{3}-\d{4}-[A-Z0-9]{6}/i;

/** Extrait le code de lot d'un contenu de QR (URL /scan/{code} ou code seul). */
export function codeDepuisQr(contenu: string): string | null {
  const m = MOTIF_CODE.exec(contenu);
  return m ? m[0].toUpperCase() : null;
}

interface Detecteur {
  detect: (source: HTMLVideoElement) => Promise<{ rawValue: string }[]>;
}

declare global {
  interface Window {
    BarcodeDetector?: new (options: { formats: string[] }) => Detecteur;
  }
}

/**
 * Lecture du QR par la caméra du téléphone (API BarcodeDetector, disponible sur Chrome Android).
 * Sur les navigateurs sans cette API, le bouton n'apparaît pas : le code se saisit à la main.
 */
export function ScanQr({ onCode }: { onCode: (code: string) => void }) {
  const { t } = useTranslation();
  const [actif, setActif] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const disponible = typeof window !== "undefined" && "BarcodeDetector" in window && !!navigator.mediaDevices;

  useEffect(() => {
    if (!actif || !window.BarcodeDetector) return;
    const detecteur = new window.BarcodeDetector({ formats: ["qr_code"] });
    let flux: MediaStream | null = null;
    let arret = false;
    void navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(async (f) => {
      flux = f;
      if (!video.current) return;
      video.current.srcObject = f;
      await video.current.play();
      while (!arret && video.current) {
        const trouves = await detecteur.detect(video.current).catch(() => []);
        const code = trouves.map((x) => codeDepuisQr(x.rawValue)).find(Boolean);
        if (code) {
          onCode(code);
          setActif(false);
          break;
        }
        await new Promise((r) => setTimeout(r, 300));
      }
    });
    return () => {
      arret = true;
      flux?.getTracks().forEach((piste) => piste.stop());
    };
  }, [actif, onCode]);

  if (!disponible) return null;
  return (
    <div className="flex flex-col gap-2">
      {actif && <video ref={video} className="w-full rounded-xl" muted playsInline />}
      <Bouton type="button" variante="secondaire" icone="qr" onClick={() => setActif((a) => !a)}>
        {t("transports.scanner")}
      </Bouton>
    </div>
  );
}
