"""Generate synthetic department files (one per supported format) to demo the import module."""
from pathlib import Path

import docx
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "samples"
OUT.mkdir(exist_ok=True)

wb = Workbook()
ws = wb.active
ws.title = "Enseignants"
ws.append(["Nom", "Prénom", "Email", "Téléphone", "Grade", "Spécialité", "Charge horaire", "Niveaux", "Modules"])
ws.append(["Merabet", "Lyes", "lyes.merabet@univ-demo.example", "0555 20 00 01", "MCB", "Algorithmique", 13.5, "L1, L2, L3", "ASD1, ASD2, TL"])
ws.append(["Saidi", "Nour", "nour.saidi@univ-demo.example", "0555 20 00 02", "MAA", "Réseaux", 15, "L1, L2, L3, M1", "RES1, RES2"])
ws.append(["Bouali", "Inès", "ines.bouali@univ-demo.example", "+213 555 20 00 03", "Professeur", "Intelligence artificielle", 9, "M1, M2", "ML, DL, VIS"])
ws.append(["=HYPERLINK(\"http://evil\")", "Test", "bad@univ-demo.example", "", "MAA", "", 12, "L1", ""])
wb.save(OUT / "enseignants.xlsx")

(OUT / "modules.csv").write_text(
    "Code;Intitulé;Niveau;Semestre;Filière;Cours;TD;TP;En ligne\n"
    "RO2;Recherche opérationnelle avancée;M1;S2;IA;1;1;0;0\n"
    "CRYPTO2;Cryptographie appliquée;M1;S2;CYB;1;1;1;0\n"
    "WEB2;Programmation web avancée;L3;S6;ISIL;1;0;1;0\n", encoding="utf-8")

d = docx.Document()
d.add_heading("Liste des groupes – Département d'Informatique (données synthétiques)", 1)
t = d.add_table(rows=1, cols=6)
for i, h in enumerate(["Filière", "Niveau", "Semestre", "Section", "Groupe", "Effectif"]):
    t.rows[0].cells[i].text = h
for row in (["INF", "L2", "S3", "A", "G4", "31"], ["IA", "M1", "S1", "A", "G2", "18"], ["XYZ", "L1", "S1", "A", "G9", "20"]):
    cells = t.add_row().cells
    for i, v in enumerate(row):
        cells[i].text = v
d.save(OUT / "groupes.docx")

c = canvas.Canvas(str(OUT / "salles.pdf"), pagesize=A4)
c.setFont("Helvetica-Bold", 13)
c.drawString(60, 800, "Inventaire des salles (synthétique)")
c.setFont("Helvetica", 11)
for i, line in enumerate(["Salle | Nom | Type | Capacité | Equipements | Bloc",
                          "TD-11 | Salle TD 11 | TD | 40 | projector | B",
                          "TP-07 | Salle machines 07 | TP | 36 | computers, projector | C",
                          "AMPHI-E | Amphithéâtre E | Amphi | 150 | projector, sound_system | A"]):
    c.drawString(60, 760 - 22 * i, line)
c.save()
print("Samples written to", OUT)
