# Slotify – Planification universitaire intelligente et optimisation des ressources

**Le problème.** Chaque semestre, un département algérien construit à la main ses emplois du temps : des
centaines de séances à placer entre enseignants, sections, salles et examens. Il faut des jours de travail,
les collisions sont fréquentes, et chaque absence d'enseignant impose de tout refaire.

**La solution.** Slotify calcule automatiquement un emploi du temps **sans aucun conflit**, l'explique et
l'adapte (remplacements, Ramadan, examens). Il fonctionne **hors ligne, sur un PC portable ordinaire, sans
carte graphique**, et lit les fichiers existants du département (Excel, Word, PDF, CSV…) sans rien modifier aux systèmes en place.

**L'IA utilisée (approche).** Il ne s'agit pas d'un chatbot. Le cœur est un **moteur d'optimisation par
contraintes** (Google OR-Tools CP-SAT, open source) :
1. il affecte les enseignants (qualification, niveau, charge équilibrée) ;
2. il place chaque séance dans un créneau et une salle ;
3. il respecte toujours les **15 règles obligatoires** : pas de double affectation, capacité, équipements, vendredi férié, 5 jours d'étude et 1 jour de repos, etc. ;
4. il **minimise les gênes** : trous dans les journées, changements de salle, places vides, horaires tardifs ;
5. un **vérificateur indépendant** contrôle chaque résultat.

Si un placement est impossible, Slotify **dit pourquoi** et propose une correction. L'**assistant** du tableau
de bord tient un dialogue guidé en français, en arabe ou en anglais, explique les fonctions et règles de planification,
et répond à des questions de suivi sans modèle génératif ni connexion Internet.
Il affiche les vraies salles, programmes, groupes, enseignants et modules ; il peut créer des salles, programmes,
enseignants et sections, modifier ou supprimer une salle, et proposer le déplacement ou l'échange de salles
de séances. Les changements sont présentés avant confirmation par bouton ou par réponse (« oui ») ; « autre »
permet de parcourir les créneaux alternatifs. Ce dialogue local comprend des demandes ciblées, pas une conversation libre.

**Résultats mesurés** (données synthétiques : 17 sections, 491 étudiants, 37 enseignants, 74 modules,
23 salles ; mesures du script `scripts/benchmark.py`, détail dans `docs/BENCHMARK.md`) :

| Semestres | Durée de calcul | Séances placées | Conflits | Règles respectées | Coût Slotify | Coût méthode simple | Gain |
|---|---|---|---|---|---|---|---|
| impairs | 10 s | 170 / 170 | 0 | 15 / 15 | 474 | 1009 | −53 % |
| impairs | 30 s | 170 / 170 | 0 | 15 / 15 | 370 | 1047 | −65 % |
| pairs | 10 s | 129 / 129 | 0 | 15 / 15 | 352 | 729 | −52 % |
| pairs | 30 s | 129 / 129 | 0 | 15 / 15 | 258 | 782 | −67 % |

Le « coût » est le score des gênes ; plus il est bas, mieux c'est. Examens : 46 examens planifiés sur 46, sans collision.
**Matériel de mesure** : processeur 4 cœurs, 15,7 Go de RAM, sans GPU ; mémoire maximale utilisée par Slotify : 0,66 à 0,74 Go. Temps de réponse de l'assistant : moins d'une seconde.

**Démo en direct (3 cas du jury).** Tout se fait dans l'interface, sans retouche manuelle :
- importer le fichier du jury (page « Imports », correspondance des colonnes si besoin) ;
- générer l'emploi du temps (30 s) ;
- poser la question à l'assistant ou utiliser la page concernée (remplacement, examens, Ramadan…).

## Installation (Windows)
- **Utilisateur** : lancer `Slotify-1.0.0-x64-nsis.exe` (raccourcis Bureau et menu Démarrer). Python, Node.js et Internet ne sont pas nécessaires ; les données sont stockées dans `%APPDATA%\Slotify`.
- **Développeur** : guide pas à pas dans `docs/INSTALLATION_WINDOWS.pdf`. L'installation se fait avec `scripts\setup.ps1`, le lancement avec `scripts\start.ps1`, et la construction de l'installeur avec `scripts\build_windows.ps1` ou automatiquement par GitHub Actions.
- **Comptes de démonstration** (à changer dans « Sécurité ») : `admin` / `Admin@2026` · `planner` / `Planner@2026` · `viewer` / `Viewer@2026`.

## Contenu et limites
- **Fonctions** :
  - tableau de bord avec assistant ;
  - structure, spécialités, groupes et sections (répartition automatique des étudiants), étudiants, enseignants, modules ;
  - salles, équipements, bureaux (3 enseignants maximum) ;
  - générateur IA, résultats, analyse des conflits, carte d'occupation ;
  - examens et surveillants, remplacements, mode Ramadan ;
  - imports intelligents ;
  - exports PDF, Excel, Word et CSV ;
  - sécurité : intégrité SHA-256, Argon2id, rôles ;
  - interface en français, arabe (de droite à gauche) et anglais.
- **Tests** : 30 tests automatiques (`cd backend` puis `python -m pytest`).
- **Technologies (open source)** : OR-Tools, FastAPI, SQLite, React, Tailwind, Electron ; liste complète dans `docs/DEPENDENCIES.md`. Détails techniques dans `docs/OPTIMIZATION_MODEL.md` et `docs/SECURITY.md`.
- **Limites assumées** :
  - les documents exportés sont en français ou en anglais (pas encore en arabe) ;
  - les PDF scannés et les images nécessitent le moteur OCR Tesseract, optionnel ;
  - l'assistant utilise un dialogue guidé local (pas un modèle de langage génératif) ; certaines opérations, comme modifier les fiches des enseignants ou programmes, restent à faire depuis leurs pages ;
  - l'installeur est construit et testé sous Windows x64 uniquement ;
  - un seul département à la fois (architecture prête pour plusieurs).

Données 100 % synthétiques (aucune donnée personnelle réelle). Outils d'IA utilisés pour coder ; chaque partie est expliquée dans `docs/`.
