import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Notification } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateHeure } from "../composants/Ui";

/** Notifications de l'utilisateur (dans l'application ; les SMS sont SIMULÉS, voir la console d'administration). */
export function Notifications() {
  const { t, i18n } = useTranslation();
  const notifs = useDonnees<{ non_lues: number; notifications: Notification[] }>("/notifications?limite=100");
  const d = Array.isArray(notifs.donnees?.notifications) ? notifs.donnees : undefined;
  return (
    <Page titre={t("notifications.titre")} retour="/tableau" ecran="notifications">
      <Section titre={t("notifications.non_lues", { n: d?.non_lues ?? 0 })} icone="cloche" testid="notifications">
        {d && d.non_lues > 0 && (
          <Bouton variante="secondaire" onClick={() => api("POST", "/notifications/tout-lu").then(notifs.recharger)}>
            {t("notifications.tout_lu")}
          </Bouton>
        )}
        <Etat chargement={notifs.chargement && !d} erreur={notifs.erreur}>
          {d?.notifications.length === 0 && <p className="text-encre/70">{t("notifications.aucune")}</p>}
          <ul className="mt-2 flex flex-col gap-2">
            {d?.notifications.map((n) => (
              <li key={n.id} className={`rounded-xl border-2 p-3 ${n.lu ? "border-encre/10" : "border-foret"}`} data-type={n.type} data-lu={n.lu}>
                <p className="flex flex-wrap items-center gap-2 font-bold">
                  {n.titre} {!n.lu && <Pastille teinte="vert">{t("notifications.nouveau")}</Pastille>}
                </p>
                <p>{n.contenu}</p>
                <p className="text-sm text-encre/70">{dateHeure(n.envoye_le, i18n.language)}</p>
                <div className="flex flex-wrap gap-3">
                  {n.lien && (
                    <Link to={n.lien} className="min-h-12 py-3 font-semibold text-foret underline">
                      {t("notifications.ouvrir")}
                    </Link>
                  )}
                  {!n.lu && (
                    <button
                      type="button"
                      className="min-h-12 font-semibold text-foret"
                      onClick={() => api("POST", `/notifications/${n.id}/lu`).then(notifs.recharger)}
                    >
                      {t("notifications.marquer_lu")}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
      <PreferencesNotifications />
    </Page>
  );
}

interface Preferences {
  canaux: string[];
  email: string | null;
  disponibles: { canal: string; simule: boolean }[];
}

interface Envoi {
  canal: string;
  statut: string;
  destinataire: string | null;
  detail: string | null;
  le: string;
}

/** Clé VAPID (base64 url) → octets, format attendu par pushManager.subscribe. */
function octetsCle(base64: string): Uint8Array {
  const complet = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(complet), (c) => c.charCodeAt(0));
}

/** Choix des canaux (A14.1) : Web Push réel, SMS / e-mail / WhatsApp SIMULÉS, journal d'envoi visible. */
export function PreferencesNotifications() {
  const { t, i18n } = useTranslation();
  const prefs = useDonnees<Preferences>("/notifications/preferences");
  const envois = useDonnees<Envoi[]>("/notifications/envois?limite=20");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const p = prefs.donnees && Array.isArray(prefs.donnees.canaux) ? prefs.donnees : undefined;
  const agir = async (action: () => Promise<string>) => {
    setErreur(null);
    setMessage(null);
    try {
      setMessage(await action());
      prefs.recharger();
      envois.recharger();
    } catch (x) {
      setErreur(x instanceof Error && !("code" in x) ? x.message : messageErreur(x, t));
    }
  };
  const basculer = (canal: string) =>
    agir(async () => {
      const canaux = p!.canaux.includes(canal) ? p!.canaux.filter((c) => c !== canal) : [...p!.canaux, canal];
      await api("PUT", "/notifications/preferences", { canaux, email: email || undefined });
      return t("preferences.enregistre");
    });
  const abonner = () =>
    agir(async () => {
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) throw new Error(t("preferences.push_indisponible"));
      if ((await Notification.requestPermission()) !== "granted") throw new Error(t("preferences.push_refuse"));
      const enregistrement = await navigator.serviceWorker.register("/sw.js");
      await navigator.serviceWorker.ready;
      const { cle_publique } = await api<{ cle_publique: string }>("GET", "/notifications/push/cle");
      const abonnement = await enregistrement.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: octetsCle(cle_publique) as BufferSource,
      });
      await api("POST", "/notifications/push/abonnements", abonnement.toJSON());
      return t("preferences.push_ok");
    });
  return (
    <Section titre={t("preferences.titre")} icone="cloche" testid="preferences">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && <p role="status" className="rounded-xl bg-foret/10 p-3">{message}</p>}
      <Etat chargement={prefs.chargement && !p} erreur={prefs.erreur}>
        {p && (
          <>
            <ul className="flex flex-col gap-1">
              {p.disponibles.map((c) => (
                <li key={c.canal}>
                  <label className="flex min-h-12 items-center gap-3">
                    <input
                      type="checkbox"
                      className="size-6"
                      checked={p.canaux.includes(c.canal)}
                      disabled={c.canal === "app"}
                      onChange={() => basculer(c.canal)}
                    />
                    {t(`preferences.canaux.${c.canal}`)} {c.simule && <BadgeSimule texte="SIMULÉ" />}
                  </label>
                </li>
              ))}
            </ul>
            <Champ
              libelle={t("preferences.email")}
              aide={p.email ? t("preferences.email_actuel", { email: p.email }) : undefined}
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <div className="grid gap-2 sm:grid-cols-2">
              <Bouton variante="secondaire" icone="cloche" onClick={abonner}>
                {t("preferences.activer_push")}
              </Bouton>
              <Bouton
                variante="secondaire"
                icone="etincelle"
                onClick={() => agir(async () => (await api("POST", "/notifications/test"), t("preferences.test_envoye")))}
              >
                {t("preferences.tester")}
              </Bouton>
            </div>
          </>
        )}
      </Etat>
      <h3 className="mt-3 font-bold">{t("preferences.journal")}</h3>
      <ul className="flex flex-col gap-1 text-sm" data-testid="journal-envois">
        {(Array.isArray(envois.donnees) ? envois.donnees : []).map((e, i) => (
          <li key={i} className="flex flex-wrap gap-2 rounded-lg bg-encre/5 p-2" data-canal={e.canal} data-statut={e.statut}>
            <strong>{t(`preferences.canaux.${e.canal}`)}</strong>
            <span>{t(`preferences.statuts.${e.statut}`)}</span>
            {e.destinataire && <span className="font-mono">{e.destinataire}</span>}
            <span className="text-encre/70">{dateHeure(e.le, i18n.language)}</span>
          </li>
        ))}
      </ul>
    </Section>
  );
}
