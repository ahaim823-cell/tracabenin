import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, dateCourte, dateHeure } from "../composants/Ui";

interface Personne {
  id: string;
  nom: string;
  organisation: string | null;
}

interface Conversation {
  avec: Personne;
  dernier: string;
  le: string;
  non_lus: number;
}

interface Diffusion {
  id: string;
  type: string;
  titre: string;
  contenu: string;
  emetteur: string;
  cible: Record<string, string | null>;
  date_evenement: string | null;
  lieu: string | null;
  nb_destinataires: number;
  cree_le: string;
  emise?: boolean;
}

const FILIERES = ["anacarde", "ananas", "soja", "karite"];

function zoneTexte(classe = "") {
  return `min-h-24 w-full rounded-xl border-2 border-encre/30 bg-white p-3 text-lg focus:border-foret ${classe}`;
}

// --- Messagerie (A14.3) ------------------------------------------------------------------------------------

export function Messagerie() {
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const conversations = useDonnees<Conversation[]>("/messages");
  const [q, setQ] = useState("");
  const contacts = useDonnees<Personne[]>(q.length >= 2 ? `/messagerie/contacts?q=${encodeURIComponent(q)}` : null);
  const liste = Array.isArray(conversations.donnees) ? conversations.donnees : [];
  return (
    <Page titre={t("messagerie.titre")} retour="/tableau">
      <Section titre={t("messagerie.nouveau")} icone="bulle">
        <Champ libelle={t("messagerie.rechercher")} value={q} onChange={(e) => setQ(e.target.value)} />
        <ul className="mt-2 flex flex-col gap-1" data-testid="contacts">
          {(Array.isArray(contacts.donnees) ? contacts.donnees : []).map((c) => (
            <li key={c.id}>
              <button type="button" className="min-h-12 w-full rounded-xl bg-foret/5 p-2 text-left" onClick={() => naviguer(`/messagerie/${c.id}`)}>
                <strong>{c.nom}</strong> {c.organisation && <span className="text-encre/70">· {c.organisation}</span>}
              </button>
            </li>
          ))}
        </ul>
      </Section>
      <Section titre={t("messagerie.conversations")} icone="liste" testid="conversations">
        <Etat chargement={conversations.chargement && !conversations.donnees} erreur={conversations.erreur}>
          {liste.length === 0 && <p className="text-encre/70">{t("messagerie.aucune")}</p>}
          <div className="flex flex-col gap-2">
            {liste.map((c) => (
              <LigneLien key={c.avec.id} vers={`/messagerie/${c.avec.id}`}>
                <span className="flex-1">
                  <strong>{c.avec.nom}</strong>
                  {c.avec.organisation && <span className="text-encre/70"> · {c.avec.organisation}</span>}
                  <span className="block text-sm text-encre/70">
                    {c.dernier} · {dateHeure(c.le, i18n.language)}
                  </span>
                </span>
                {c.non_lus > 0 && <Pastille teinte="vert">{c.non_lus}</Pastille>}
              </LigneLien>
            ))}
          </div>
        </Etat>
      </Section>
    </Page>
  );
}

export function FilMessages() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const fil = useDonnees<{ avec: Personne; messages: { id: string; de_moi: boolean; contenu: string; le: string }[] }>(`/messages/${id}`);
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const envoyer = async (e: FormEvent) => {
    e.preventDefault();
    if (!texte.trim()) return;
    setErreur(null);
    try {
      await api("POST", "/messages", { destinataire_id: id, contenu: texte });
      setTexte("");
      fil.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  const messages = Array.isArray(fil.donnees?.messages) ? fil.donnees.messages : [];
  return (
    <Page titre={fil.donnees?.avec?.nom ?? t("messagerie.titre")} retour="/messagerie">
      <Etat chargement={fil.chargement && !fil.donnees} erreur={fil.erreur}>
        <ul className="flex flex-col gap-2" data-testid="fil">
          {messages.map((m) => (
            <li key={m.id} className={`max-w-[85%] rounded-2xl p-3 ${m.de_moi ? "self-end bg-foret text-white" : "self-start bg-white"}`}>
              <p>{m.contenu}</p>
              <p className="text-xs opacity-70">{dateHeure(m.le, i18n.language)}</p>
            </li>
          ))}
        </ul>
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <form onSubmit={envoyer} className="flex flex-col gap-2">
        <label className="font-semibold" htmlFor="message">
          {t("messagerie.votre_message")}
        </label>
        <textarea id="message" className={zoneTexte()} value={texte} onChange={(e) => setTexte(e.target.value)} maxLength={2000} />
        <Bouton type="submit" icone="bulle" disabled={!texte.trim()}>
          {t("messagerie.envoyer")}
        </Bouton>
      </form>
    </Page>
  );
}

// --- Diffusions et événements (A14.4, A14.5) ---------------------------------------------------------------

function FormulaireDiffusion({ onDiffusee }: { onDiffusee: () => void }) {
  const { t } = useTranslation();
  const [type, setType] = useState("avis");
  const [titre, setTitre] = useState("");
  const [contenu, setContenu] = useState("");
  const [filiere, setFiliere] = useState("");
  const [commune, setCommune] = useState("");
  const [dateEvt, setDateEvt] = useState("");
  const [lieu, setLieu] = useState("");
  const [sms, setSms] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const evenement = type === "evenement" || type === "formation";
  const envoyer = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    try {
      const r = await api<{ organisations_ciblees: number; nb_destinataires: number }>("POST", "/diffusions", {
        type,
        titre,
        contenu,
        filiere: filiere || null,
        commune: commune || null,
        date_evenement: evenement ? dateEvt || null : null,
        lieu: evenement ? lieu || null : null,
        sms,
      });
      setMessage(t("diffusions.envoyee", { orgs: r.organisations_ciblees, n: r.nb_destinataires }));
      setTitre("");
      setContenu("");
      onDiffusee();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  return (
    <Section titre={t("diffusions.nouvelle")} icone="cloche" testid="form-diffusion">
      <form onSubmit={envoyer} className="flex flex-col gap-3">
        <Liste libelle={t("diffusions.type")} value={type} onChange={(e) => setType(e.target.value)}>
          {["avis", "campagne", "evenement", "formation"].map((x) => (
            <option key={x} value={x}>
              {t(`diffusions.types.${x}`)}
            </option>
          ))}
        </Liste>
        <Champ libelle={t("diffusions.titre_champ")} value={titre} onChange={(e) => setTitre(e.target.value)} required minLength={3} />
        <label className="font-semibold" htmlFor="contenu-diffusion">
          {t("diffusions.contenu")}
        </label>
        <textarea id="contenu-diffusion" className={zoneTexte()} value={contenu} onChange={(e) => setContenu(e.target.value)} required minLength={3} />
        <Liste libelle={t("diffusions.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
          <option value="">{t("diffusions.toutes")}</option>
          {FILIERES.map((f) => (
            <option key={f} value={f}>
              {t(`filiere.${f}`)}
            </option>
          ))}
        </Liste>
        <Champ libelle={t("diffusions.commune")} value={commune} onChange={(e) => setCommune(e.target.value)} />
        {evenement && (
          <>
            <Champ libelle={t("diffusions.date")} type="date" value={dateEvt} onChange={(e) => setDateEvt(e.target.value)} required />
            <Champ libelle={t("diffusions.lieu")} value={lieu} onChange={(e) => setLieu(e.target.value)} />
          </>
        )}
        <label className="flex min-h-12 items-center gap-3">
          <input type="checkbox" className="size-6" checked={sms} onChange={(e) => setSms(e.target.checked)} />
          {t("diffusions.sms")} <BadgeSimule texte="SIMULÉ" />
        </label>
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        {message && (
          <p role="status" className="rounded-xl bg-foret/10 p-3" data-testid="diffusion-envoyee">
            {message}
          </p>
        )}
        <Bouton type="submit" icone="cloche">
          {t("diffusions.diffuser")}
        </Bouton>
      </form>
    </Section>
  );
}

function CarteDiffusion({ d }: { d: Diffusion }) {
  const { t, i18n } = useTranslation();
  return (
    <li className="rounded-xl border-2 border-encre/10 p-3" data-type={d.type}>
      <p className="flex flex-wrap items-center gap-2 font-bold">
        <Pastille teinte={d.type === "avis" ? "jaune" : "vert"}>{t(`diffusions.types.${d.type}`)}</Pastille>
        <Link to={`/diffusions/${d.id}`} className="underline">
          {d.titre}
        </Link>
      </p>
      <p className="text-sm text-encre/70">
        {d.emetteur} · {dateCourte(d.cree_le, i18n.language)}
        {d.date_evenement && ` · ${t("diffusions.le", { date: dateCourte(d.date_evenement, i18n.language) })}`}
        {d.lieu && ` · ${d.lieu}`}
        {d.emise && ` · ${t("diffusions.destinataires", { n: d.nb_destinataires })}`}
      </p>
    </li>
  );
}

export function Diffusions() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const liste = useDonnees<Diffusion[]>("/diffusions");
  const emetteur =
    ["cooperative", "institution"].includes(utilisateur?.organisation?.type_acteur ?? "") &&
    utilisateur?.roles.some((r) => ["gestionnaire_org", "auditeur", "agent_terrain", "admin"].includes(r));
  const d = Array.isArray(liste.donnees) ? liste.donnees : [];
  return (
    <Page titre={t("diffusions.titre")} retour="/tableau">
      <Link to="/evenements" className="font-semibold text-foret underline">
        {t("diffusions.agenda")}
      </Link>
      {emetteur && <FormulaireDiffusion onDiffusee={liste.recharger} />}
      <Section titre={t("diffusions.recues")} icone="cloche" testid="diffusions">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {d.length === 0 && <p className="text-encre/70">{t("diffusions.aucune")}</p>}
          <ul className="flex flex-col gap-2">
            {d.map((x) => (
              <CarteDiffusion key={x.id} d={x} />
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}

export function DiffusionDetail() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const d = useDonnees<Diffusion>(`/diffusions/${id}`);
  return (
    <Page titre={d.donnees?.titre ?? t("diffusions.titre")} retour="/diffusions">
      <Etat chargement={d.chargement && !d.donnees} erreur={d.erreur}>
        {d.donnees && (
          <Section titre={t(`diffusions.types.${d.donnees.type}`)} icone="cloche" testid="diffusion">
            <p className="text-lg">{d.donnees.contenu}</p>
            <p className="mt-2 text-sm text-encre/70">
              {d.donnees.emetteur} · {dateCourte(d.donnees.cree_le, i18n.language)}
            </p>
            {d.donnees.date_evenement && (
              <p className="font-semibold">
                {t("diffusions.le", { date: dateCourte(d.donnees.date_evenement, i18n.language) })}
                {d.donnees.lieu && ` — ${d.donnees.lieu}`}
              </p>
            )}
          </Section>
        )}
      </Etat>
    </Page>
  );
}

export function Evenements() {
  const { t } = useTranslation();
  const liste = useDonnees<Diffusion[]>("/evenements");
  const d = Array.isArray(liste.donnees) ? liste.donnees : [];
  return (
    <Page titre={t("diffusions.agenda")} retour="/diffusions">
      <Section titre={t("diffusions.a_venir")} icone="calendrier" testid="evenements">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {d.length === 0 && <p className="text-encre/70">{t("diffusions.aucun_evenement")}</p>}
          <ul className="flex flex-col gap-2">
            {d.map((x) => (
              <CarteDiffusion key={x.id} d={x} />
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}

// --- Forum (A15.5) -----------------------------------------------------------------------------------------

interface Sujet {
  id: string;
  titre: string;
  filiere: string | null;
  auteur: string;
  reponses: number;
  cree_le: string;
}

export function Forum() {
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const [filiere, setFiliere] = useState("");
  const liste = useDonnees<Sujet[]>(`/forum${filiere ? `?filiere=${filiere}` : ""}`);
  const [titre, setTitre] = useState("");
  const [contenu, setContenu] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const sujets = Array.isArray(liste.donnees) ? liste.donnees : [];
  return (
    <Page titre={t("forum.titre")} retour="/formation">
      <Liste libelle={t("forum.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
        <option value="">{t("diffusions.toutes")}</option>
        {FILIERES.map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      <Section titre={t("forum.sujets")} icone="bulle" testid="forum">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {sujets.length === 0 && <p className="text-encre/70">{t("forum.aucun")}</p>}
          <div className="flex flex-col gap-2">
            {sujets.map((s) => (
              <LigneLien key={s.id} vers={`/forum/${s.id}`}>
                <span className="flex-1">
                  <strong>{s.titre}</strong>
                  <span className="block text-sm text-encre/70">
                    {s.auteur} · {dateCourte(s.cree_le, i18n.language)} · {t("forum.reponses", { n: s.reponses })}
                  </span>
                </span>
              </LigneLien>
            ))}
          </div>
        </Etat>
      </Section>
      <Section titre={t("forum.nouveau")} icone="ajouter">
        <form
          className="flex flex-col gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setErreur(null);
            try {
              const r = await api<{ id: string }>("POST", "/forum", { titre, contenu, filiere: filiere || null });
              naviguer(`/forum/${r.id}`);
            } catch (x) {
              setErreur(messageErreur(x, t));
            }
          }}
        >
          <Champ libelle={t("forum.question")} value={titre} onChange={(e) => setTitre(e.target.value)} required minLength={3} />
          <label className="font-semibold" htmlFor="contenu-sujet">
            {t("forum.details")}
          </label>
          <textarea id="contenu-sujet" className={zoneTexte()} value={contenu} onChange={(e) => setContenu(e.target.value)} required minLength={3} />
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
          <Bouton type="submit" icone="bulle">
            {t("forum.publier")}
          </Bouton>
        </form>
      </Section>
    </Page>
  );
}

export function SujetForum() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const naviguer = useNavigate();
  const s = useDonnees<{
    titre: string;
    contenu: string;
    auteur: string;
    cree_le: string;
    reponses: { id: string; auteur: string; contenu: string; cree_le: string }[];
  }>(`/forum/${id}`);
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const reponses = Array.isArray(s.donnees?.reponses) ? s.donnees.reponses : [];
  return (
    <Page titre={s.donnees?.titre ?? t("forum.titre")} retour="/forum">
      <Etat chargement={s.chargement && !s.donnees} erreur={s.erreur}>
        {s.donnees && (
          <Section titre={s.donnees.auteur} icone="utilisateur" testid="sujet">
            <p className="text-lg">{s.donnees.contenu}</p>
            <p className="text-sm text-encre/70">{dateHeure(s.donnees.cree_le, i18n.language)}</p>
          </Section>
        )}
        <ul className="flex flex-col gap-2" data-testid="reponses">
          {reponses.map((r) => (
            <li key={r.id} className="rounded-xl bg-white p-3">
              <p className="font-semibold">{r.auteur}</p>
              <p>{r.contenu}</p>
              <p className="text-xs text-encre/70">{dateHeure(r.cree_le, i18n.language)}</p>
            </li>
          ))}
        </ul>
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <form
        className="flex flex-col gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          setErreur(null);
          try {
            await api("POST", `/forum/${id}/reponses`, { contenu: texte });
            setTexte("");
            s.recharger();
          } catch (x) {
            setErreur(messageErreur(x, t));
          }
        }}
      >
        <label className="font-semibold" htmlFor="reponse">
          {t("forum.repondre")}
        </label>
        <textarea id="reponse" className={zoneTexte()} value={texte} onChange={(e) => setTexte(e.target.value)} required />
        <Bouton type="submit" icone="bulle" disabled={!texte.trim()}>
          {t("forum.envoyer")}
        </Bouton>
      </form>
      {utilisateur?.roles.includes("admin") && (
        <Bouton
          variante="danger"
          icone="croix"
          onClick={async () => {
            await api("POST", `/forum/${id}/masquer`);
            naviguer("/forum");
          }}
        >
          {t("forum.masquer")}
        </Bouton>
      )}
    </Page>
  );
}
