# Slotify – fonctionnalités, vérifications et limites

## Recette (critères d'acceptation) – état vérifié

| # | Critère | État | Comment c'est vérifié |
|---|---|---|---|
| 1 | Identité Slotify cohérente (logo, connexion, barre latérale, icône, écran de démarrage, PDF) | ✅ | Captures Playwright ; pied de page des PDF « Généré par Slotify » |
| 2 | Connexion centrée et fonctionnelle (vraie authentification Argon2id) | ✅ | Playwright + tests API |
| 3 | Français langue par défaut | ✅ | `fallbackLng: "fr"`, premier lancement |
| 4 | Arabe : toute l'interface passe de droite à gauche | ✅ | `dir="rtl"` vérifié (Playwright), police Cairo intégrée |
| 5 | Anglais : toute l'interface est traduite | ✅ | 661 clés présentes dans les 3 langues (`frontend/scripts/i18n-check.mjs`) |
| 6 | La langue est conservée après redémarrage | ✅ | `localStorage` vérifié après rechargement |
| 7 | Création et gestion des sections | ✅ | `test_slotify.py` (création, déplacement, suppression protégée) |
| 8 | Répartition automatique des étudiants | ✅ | 134 étudiants de L1 → 2 groupes × 3 sections ≤ 30 |
| 9 | Emploi du temps respectant sections et cours partagés | ✅ | Chaque cours de L1 est commun aux sections de son groupe ; 15/15 contraintes |
| 10 | L'assistant lit les vraies données | ✅ | Effectifs, salles libres, conflits issus de la base |
| 11 | L'assistant exécute des opérations validées | ✅ | Aperçu, confirmation, transaction ; action à usage unique ; lecture seule refusée |
| 12 | L'assistant fonctionne hors ligne | ✅ | Analyse locale (aucun LLM, aucune API) |
| 13 | Excel/CSV de structures différentes analysés | ✅ | En-têtes FR/AR/EN, ordre libre, correspondance manuelle |
| 14 | PDF, Word et autres formats importés localement | ✅ | DOCX, PDF texte, ODS, TSV, JSON, XML testés ; XLS via xlrd (non testé sur un vrai fichier) |
| 15 | Aperçu et validation avant import | ✅ | Statut par ligne, doublons, formules refusées |
| 16 | Optimisation existante préservée | ✅ | 30 tests, dont les 24 d'origine |
| 17 | Tableau de bord sur données réelles | ✅ | Endpoint `/api/dashboard` |
| 18 | Installeur Windows fonctionnel | ⏳ | Construit par GitHub Actions (`windows-installer.yml`), qui teste l'exécutable sous Windows ; recette identique validée sous Linux |
| 19 | Raccourci Bureau qui ouvre Slotify | ⏳ | Configuration NSIS `createDesktopShortcut: always` ; à confirmer sur l'installeur Windows |
| 20 | Données conservées après fermeture et réouverture | ✅ | Backend empaqueté : redémarrage vérifié, intégrité OK |
| 21 | Fonctionne sans outils de développement | ✅ | Backend PyInstaller autonome + Electron |
| 22 | Aucun bouton factice ni page vide | ✅ | Les 23 pages parcourues sans erreur console |
| 23 | Dialogue local avec affichage, commandes et confirmations écrites | ⏳ | Couche de dialogue reliée aux routes existantes ; parcours de démonstration à exécuter |

## Base de données et migration
- Migration `0002` : capacité par section, et unicité d'une section *dans son groupe*.
- Sauvegarde automatique avant migration dans `data/backups/`.
- Clés étrangères désactivées pendant la reconstruction de table, puis contrôle `foreign_key_check`.
- Testée sur une copie de la base de la version précédente : aucune ligne perdue, aucune violation.
- La base de l'ancien nom (`uniplan.db`) est renommée en place ; ses empreintes SHA-256 restent valides.

## Limites connues (assumées)
1. Les documents exportés sont en français (par défaut) ou en anglais. En arabe, l'export produit du français, car l'arabe dans un PDF nécessite une mise en forme typographique non disponible hors ligne.
2. L'OCR des images et des PDF scannés nécessite Tesseract, installé à part (optionnel). Sans lui, Slotify l'explique clairement.
3. Les anciens fichiers `.doc` (Word 97-2003) sont détectés mais non lus : il faut les enregistrer en `.docx`.
4. L'assistant est un dialogue guidé local, pas un modèle génératif. Il comprend des demandes ciblées, des réponses de confirmation (« oui ») et de négociation (« autre »). Il affiche les salles, programmes, groupes, enseignants et modules ; il peut créer des salles, programmes, enseignants et sections, modifier/supprimer des salles et déplacer ou échanger des séances. La modification des fiches de programme, d'enseignant ou de groupe reste dans les pages de gestion. Une demande ambiguë doit déclencher une question de précision, jamais une supposition.
5. Certains messages techniques du serveur (exemples de violations, raisons détaillées) restent en anglais à l'intérieur d'une interface traduite.
6. Windows x64 est la seule cible testée pour l'installeur. Les versions macOS et Linux sont des extensions futures.
7. Un département par installation (le modèle de données est prêt pour plusieurs).
