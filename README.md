# Slotify — l'IA légère qui construit les emplois du temps de l'université

**Le problème.** Chaque semestre, un département place à la main des centaines de séances (cours, TD, TP) entre
enseignants, sections, salles et créneaux. Cela prend des jours. Les erreurs sont fréquentes : un enseignant
placé à deux endroits, une salle trop petite, des journées trouées. À chaque absence, il faut tout refaire.

**Notre approche.** Slotify calcule l'emploi du temps automatiquement, sans conflit, et explique ses choix.
Son « IA » n'est pas un chatbot : c'est un **moteur d'optimisation par contraintes**, Google OR-Tools CP-SAT,
qui est open source.

1. Il choisit un enseignant qualifié pour chaque module et équilibre la charge de travail.
2. Il place chaque séance dans un créneau et dans une salle adaptée (capacité, équipements).
3. Il respecte toujours **15 règles obligatoires** : jamais de double réservation, vendredi libre,
   5 jours d'étude et 1 jour de repos par section…
4. Il réduit les gênes : trous dans la journée, changements de salle, places vides.
5. Un **vérificateur indépendant** recontrôle tout. Si une séance est impossible à placer, Slotify dit pourquoi.

Avec l'outil viennent aussi : examens et surveillants, séances de remplacement, mode Ramadan, et une interface en français,
arabe et anglais. Un petit assistant comprend des demandes simples (« salles libres samedi à 14h ») et
demande confirmation avant toute modification.

**Démo en direct (3 cas du jury, sans retouche manuelle).** Cas 1 : générer un emploi du temps (environ 30 s).
Cas 2 : forcer un conflit, qui est refusé et expliqué. Cas 3 : trouver une séance de remplacement. Le jury peut aussi
fournir son propre fichier Excel ou CSV.

**Résultats mesurés** (département synthétique : 491 étudiants, 17 sections, 37 enseignants, 74 modules, 23 salles) :

| Durée de calcul | Séances placées | Conflits | Règles respectées | Gênes : Slotify / méthode simple |
|---|---|---|---|---|
| 10 s | 170 / 170 | 0 | 15 / 15 | 474 / 1009 (−53 %) |
| 30 s | 170 / 170 | 0 | 15 / 15 | 370 / 1047 (−65 %) |

**Légèreté.**

- Machine de mesure : **processeur 4 cœurs (Intel Xeon 2,1 GHz), 15,7 Go de RAM, sans GPU**.
- PC de la démo : [processeur], [RAM]. À compléter avec `python scripts/benchmark.py --limits 10 30`.
- Mémoire maximale : **0,74 Go**. Assistant : réponse en **moins de 1 s**. **Fonctionne hors ligne.**
- Aucun modèle entraîné à télécharger : le problème est reconstruit à chaque calcul (≈ 30 000 variables). Moteur OR-Tools : 60 Mo ; application Windows complète : 78 Mo compressée.

**Intégration à l'existant.** Slotify lit les fichiers du département (Excel, CSV, Word, PDF, ODS) en
reconnaissant les colonnes en français, arabe ou anglais. Il montre un aperçu avant tout import, ne modifie
jamais les fichiers d'origine et produit des documents PDF, Excel, Word ou CSV. Il tourne sur un seul PC :
rien à installer sur un serveur, aucun système en place à changer.

**Lancer Slotify (Windows).** Extraire `Slotify-Portable-Windows.zip` dans Documents, puis double-cliquer sur
`Slotify.exe` (une icône est ajoutée sur le Bureau). Se connecter avec `admin` / `Admin@2026`. Le dossier se copie
sur clé USB. Version développeur : `LANCER.bat` (détails dans `docs/`).

**Limites assumées.** L'optimalité n'est pas prouvée (meilleure solution trouvée dans le temps donné) ; un seul
département par installation ; documents exportés en français ou en anglais ; la lecture des images (OCR)
demande Tesseract, à installer à part.

**Transparence.**

- Données 100 % synthétiques, aucune donnée personnelle.
- Bibliothèques open source : OR-Tools, FastAPI, SQLite, React, Tailwind CSS, Electron, pandas, openpyxl, python-docx,
  pypdf, reportlab, argon2-cffi (liste et licences : `docs/DEPENDENCIES.md`).
- **Outil d'IA utilisé pour coder** : assistant Claude (Anthropic). L'équipe a relu et testé le code, et explique chaque
  partie (`docs/`, 30 tests automatiques).
- Équipe : [noms] · Département d'informatique · [Université].
