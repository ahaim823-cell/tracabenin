import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { ReponseChat } from "../api/typesIa";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { BoutonEcouter } from "../composants/BoutonEcouter";
import { Icone } from "../composants/Icone";
import { Page } from "../composants/Page";

interface Message {
  role: "utilisateur" | "assistant";
  texte: string;
  reponse?: ReponseChat;
}

// Reconnaissance vocale du navigateur (Web Speech API) : disponible surtout sous Chrome / Android
type Reconnaissance = {
  lang: string;
  onresult: (e: { results: { 0: { transcript: string } }[] }) => void;
  onend: () => void;
  start: () => void;
};
const VOIX: Record<string, string> = { fr: "fr-FR", en: "en-US", yo: "yo-NG", fon: "fr-FR" };

function reconnaissance(): (new () => Reconnaissance) | null {
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Reconnaissance) | null;
}

/** Chatbot public (FAQ fr/en/fon/yo, TF-IDF) et assistant acheteur à partir d'un code de lot (A7.e1, A7.e2). */
export function Assistant() {
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversation, setConversation] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [ecoute, setEcoute] = useState(false);
  const Micro = typeof window !== "undefined" ? reconnaissance() : null;

  const poser = async (texte: string) => {
    if (!texte.trim()) return;
    setEnvoi(true);
    setMessages((m) => [...m, { role: "utilisateur", texte }]);
    setQuestion("");
    try {
      const r = await api<ReponseChat>("POST", "/ia/chat", {
        question: texte,
        langue: i18n.language,
        conversation_id: conversation,
      });
      setConversation(r.conversation_id);
      setMessages((m) => [...m, { role: "assistant", texte: r.reponse, reponse: r }]);
    } catch {
      setMessages((m) => [...m, { role: "assistant", texte: t("erreur.reseau", { defaultValue: "Erreur réseau" }) }]);
    } finally {
      setEnvoi(false);
    }
  };

  const envoyer = (e: FormEvent) => {
    e.preventDefault();
    void poser(question);
  };

  const parler = () => {
    if (!Micro) return;
    const r = new Micro();
    r.lang = VOIX[i18n.language] ?? "fr-FR";
    r.onresult = (e) => void poser(e.results[0][0].transcript);
    r.onend = () => setEcoute(false);
    setEcoute(true);
    r.start();
  };

  return (
    <Page titre={t("ia.assistant.titre")} retour={utilisateur ? "/tableau" : "/"}>
      <p className="rounded-2xl bg-white p-4 shadow-sm">{t("ia.assistant.accueil")}</p>
      <ul className="flex flex-col gap-3" data-testid="conversation" aria-live="polite">
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[85%] rounded-2xl p-3 ${m.role === "utilisateur" ? "self-end bg-foret text-white" : "self-start bg-white shadow-sm"}`}
            data-testid={m.role === "assistant" ? "reponse" : undefined}
          >
            <p>{m.texte}</p>
            {m.reponse && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-encre/60">
                <BoutonEcouter texte={m.texte} />
                {m.reponse.traduction_indisponible && <span>{t("ia.assistant.traduction")}</span>}
                {m.reponse.traduction_a_valider && <span>{t("ia.assistant.a_valider")}</span>}
                {m.reponse.lien && (
                  <Link to={m.reponse.lien} className="font-semibold text-foret underline">
                    {t("ia.assistant.voir_lot")}
                  </Link>
                )}
              </div>
            )}
            {m.reponse?.suggestions && m.reponse.suggestions.length > 0 && (
              <div className="mt-2 flex flex-col gap-1">
                <span className="text-xs text-encre/60">{t("ia.assistant.suggestions")}</span>
                {m.reponse.suggestions.map((s) => (
                  <button key={s} type="button" onClick={() => void poser(s)} className="text-left text-sm text-foret underline">
                    {s}
                  </button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
      <form onSubmit={envoyer} className="mt-auto flex flex-col gap-2">
        <label htmlFor="question" className="font-semibold">
          {t("ia.assistant.champ")}
        </label>
        <div className="flex gap-2">
          <input
            id="question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="min-h-14 flex-1 rounded-xl border-2 border-encre/30 bg-white px-4 text-lg focus:border-foret"
            maxLength={500}
          />
          {Micro && (
            <button
              type="button"
              onClick={parler}
              aria-label={t("ia.assistant.parler")}
              className={`inline-flex min-h-14 min-w-14 items-center justify-center rounded-xl ${ecoute ? "bg-alerte text-white" : "bg-soleil/40"}`}
            >
              <Icone nom="micro" />
            </button>
          )}
        </div>
        <Bouton type="submit" icone="bulle" disabled={envoi || !question.trim()}>
          {t("ia.assistant.envoyer")}
        </Bouton>
      </form>
    </Page>
  );
}
