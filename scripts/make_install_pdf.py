"""Genere docs/INSTALLATION_WINDOWS.pdf (guide court d'installation en francais)."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parent.parent / "docs" / "INSTALLATION_WINDOWS.pdf"
NAVY, TEAL, GREY = colors.HexColor("#1e2a5a"), colors.HexColor("#0f766e"), colors.HexColor("#f1f5f9")
body = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13)
h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=17, textColor=NAVY, leading=21)
sub = ParagraphStyle("s", parent=body, textColor=colors.HexColor("#64748b"))
h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, textColor=TEAL, spaceBefore=9, spaceAfter=3)
code = ParagraphStyle("c", fontName="Courier-Bold", fontSize=9.5, leading=12)
note = ParagraphStyle("n", parent=body, fontSize=8.5, textColor=colors.HexColor("#475569"))


def cmd(*lines):
    t = Table([[Paragraph(l, code)] for l in lines], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREY), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def steps(items):
    return [Paragraph(f"<b>{i}.</b> {t}", body) for i, t in enumerate(items, 1)]


s = [Paragraph("Slotify - Installation sur Windows", h1),
     Paragraph("Guide court. Slotify fonctionne entièrement hors ligne ; Internet n'est utile que pour construire l'application.", sub),
     Spacer(1, 6),
     Paragraph("Option A – Installeur (recommandé, aucun outil à installer)", h2),
     *steps(["Double-cliquez sur <b>Slotify-1.0.0-x64-nsis.exe</b> puis suivez l'assistant (si Windows avertit : <i>Informations complémentaires</i> puis <i>Exécuter quand même</i>).",
             "Ouvrez <b>Slotify</b> depuis l'icône du Bureau ou le menu Démarrer : le moteur local démarre seul, puis l'interface s'ouvre.",
             "Connectez-vous : <b>admin</b> / <b>Admin@2026</b> (à changer dans <b>Sécurité</b>). Les données sont conservées dans %APPDATA%\\Slotify.",
             "Sans installation : <b>Slotify-1.0.0-portable.exe</b> se lance directement (clé USB)."]),
     Paragraph("Option B – Depuis le code source (développeurs)", h2),
     Paragraph("Prérequis : <b>Python 3.13</b> (cocher <i>Add Python to PATH</i>) et <b>Node.js LTS</b>, puis redémarrer le PC. "
               "Ouvrir le dossier <b>slotify</b> dans VS Code, Terminal &gt; Nouveau terminal (<b>PowerShell</b>) :", body), Spacer(1, 3),
     cmd("Set-ExecutionPolicy -Scope Process Bypass", ".\\scripts\\setup.ps1", ".\\scripts\\start.ps1"), Spacer(1, 3),
     Paragraph("Puis ouvrir <b>http://127.0.0.1:8765</b>. Version bureau : <font face='Courier-Bold'>.\\scripts\\start.ps1 -Desktop</font>. "
               "Sans VS Code : double-clic sur <b>LANCER.bat</b>.", body),
     Paragraph("Construire l'installeur", h2),
     cmd(".\\scripts\\build_windows.ps1"), Spacer(1, 3),
     Paragraph("Résultat dans <b>desktop\\dist</b>. Le dépôt GitHub le construit aussi automatiquement (onglet <b>Actions</b> &gt; <i>Windows installer</i> &gt; artefact).", note),
     Paragraph("Premier essai", h2),
     *steps(["<b>Tableau de bord</b> : demandez à l'assistant « Combien d'étudiants sont inscrits en L1 ? ».",
             "<b>Générateur d'emploi du temps</b> : bouton <b>Générer</b> (30 à 40 s), 0 conflit.",
             "Changez la langue en haut : <b>FR · AR · EN</b> (l'arabe passe de droite à gauche)."]),
     Paragraph("Problèmes fréquents", h2)]
rows = [["Message", "Solution"],
        ["python n'est pas reconnu", "Réinstaller Python en cochant Add Python to PATH, puis redémarrer."],
        ["npm n'est pas reconnu", "Installer Node.js LTS, puis redémarrer."],
        ["Set-ExecutionPolicy n'est pas reconnu", "Le terminal est en cmd : choisir PowerShell (flèche à côté du + du terminal)."],
        ["No module named 'resource'", "Ancienne version : utiliser la dernière version de Slotify."],
        ["La page ne s'ouvre pas", "Attendre la ligne Uvicorn running, puis appuyer sur F5."]]
t = Table([[Paragraph(f"<b>{a}</b>" if i == 0 else a, body), Paragraph(f"<b>{b}</b>" if i == 0 else b, body)] for i, (a, b) in enumerate(rows)],
          colWidths=[6 * cm, 11 * cm])
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e7ff")), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
s.append(t)
SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.5 * cm,
                  title="Slotify - Installation Windows", author="Slotify").build(s)
print(OUT)
