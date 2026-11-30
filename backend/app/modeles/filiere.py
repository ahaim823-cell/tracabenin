"""Paramétrage par filière et paramètres globaux (A16.7 : nouvelle filière par configuration)."""

from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecDates, Base


class Filiere(AvecDates, Base):
    __tablename__ = "filiere"

    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    nom_i18n: Mapped[dict] = mapped_column(JSONB)
    # p_f : perte normale de la filière (fraction) ; tau : seuil d'anomalie du bilan matière
    perte_normale_pf: Mapped[float] = mapped_column(Float)
    seuil_tau: Mapped[float] = mapped_column(Float)
    etapes: Mapped[list] = mapped_column(JSONB)
    champs_specifiques: Mapped[dict] = mapped_column(JSONB, default=dict)
    seuils_grade: Mapped[dict] = mapped_column(JSONB, default=dict)
    duree_conservation_jours: Mapped[int] = mapped_column(Integer)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)


class Parametre(AvecDates, Base):
    __tablename__ = "parametre"

    cle: Mapped[str] = mapped_column(String(80), primary_key=True)
    valeur: Mapped[dict | list | float | int | str] = mapped_column(JSONB)
    description: Mapped[str] = mapped_column(String(500), default="")
