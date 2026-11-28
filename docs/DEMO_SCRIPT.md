# Vidéo de démonstration (2 minutes) – script

Préparation : installer Slotify, couper le Wi-Fi, ouvrir l'application et se connecter en `admin`. L'interface est en français.

| Temps | Écran | Action et commentaire |
|---|---|---|
| 0:00–0:12 | Connexion | « Slotify : une IA d'optimisation, pas un chatbot. Hors ligne, PC ordinaire, sans GPU. » Montrer le Wi-Fi coupé. |
| 0:12–0:30 | **Tableau de bord → Assistant** | Taper « Combien d'étudiants sont inscrits en L1 ? » (réponse issue de la base), puis « Affiche les salles libres samedi à 14h ». |
| 0:30–0:45 | Imports | Déposer `samples/enseignants.xlsx` : colonnes reconnues, ligne avec formule refusée. Valider. |
| 0:45–1:10 | **Générateur IA** | Cliquer sur Générer. Commenter : affectation des enseignants, couverture, puis courbe de l'objectif. Résultat : 0 conflit, 15/15 contraintes, coût environ −60 % par rapport à la méthode simple. |
| 1:10–1:22 | Calendrier | Glisser une séance sur un créneau occupé : refus. Cliquer une séance : alternatives classées, appliquer. |
| 1:22–1:35 | Groupes et sections | Répartition automatique de L1 en 3 sections par groupe, avec aperçu puis confirmation. |
| 1:35–1:45 | Assistant (en arabe) | Passer en **AR** : l'interface bascule de droite à gauche. « كم عدد الطلبة المسجلين في L1؟ » |
| 1:45–1:55 | Examens / Remplacement / Ramadan | Calendrier d'examens sans collision, export de la liste d'émargement en PDF. |
| 1:55–2:00 | Sécurité | Intégrité SHA-256 vérifiée. « Mesurable, explicable, hors ligne. » |

Conseil pour les 3 cas imposés par le jury : passer par la page **Imports** (correspondance manuelle si les en-têtes sont inhabituels), puis le **Générateur**, puis l'**Assistant** pour la question posée.
