#!/usr/bin/env python3
"""Baut kreisdaten.json aus den Originalquellen (DUH, DWD CatRaRE, GDV). Bricht bei jeder Unstimmigkeit ab."""
import csv, json, re, sys, subprocess, collections, datetime, pathlib, tempfile, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
DUH_URL = "https://www.duh.de/fileadmin/user_upload/download/Projektinformation/Naturschutz/Hochwasser-Check/DUH_Hochwasser_Check_2026.pdf"
GDV_URL = "https://www.gdv.de/resource/blob/216840/5c248ba0f890bc88c3d5902fd62cfcd1/datenservice-naturgefahrenreport-2026-data.pdf"
DWD = "https://opendata.dwd.de/climate_environment/CDC/event_catalogues/germany/precipitation/"
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "riskscope.de Datenbau"}), timeout=180) as r: return r.read()
dl = pathlib.Path(tempfile.mkdtemp())
for name, url in (("duh", DUH_URL), ("gdv", GDV_URL)):
    (dl / f"{name}.pdf").write_bytes(get(url))
    subprocess.run(["pdftotext", "-layout", str(dl / f"{name}.pdf"), str(dl / f"{name}.txt")], check=True)
ver = sorted(set(re.findall(r'href="(CatRaRE_v[\d.]+)/"', get(DWD).decode())))[-1]
listing = get(DWD + ver + "/data/").decode()
csvname = re.search(r'href="(CatRaRE_2001_\d{4}_W3_Eta_v[\d_]+\.csv)"', listing).group(1)
(dl / "w3.csv").write_bytes(get(DWD + ver + "/data/" + csvname))
zentren = json.load(open(ROOT / "data/kreise_zentren.json", encoding="utf-8")); out = ROOT / "data/kreisdaten.json"
def check(c, msg):
    if not c: sys.exit("QS-FEHLER: " + msg)
kreise = {rs: v for rs, v in zentren.items() if rs != "16056"}   # Eisenach seit 1.7.2021 Teil des Wartburgkreises (16063)
check(len(kreise) == 400, f"{len(kreise)} Kreise statt 400")
LAND = dict(zip("SH HH NI HB NW HE RP BW BY SL BE BB MV SN ST TH".split(), [f"{i:02d}" for i in range(1, 17)]))
def norm(s): return re.sub(r"[^a-zäöüß]", "", s.lower())
# DUH-Anhang
rows = []
lines = (dl / "duh.txt").read_text().split("\n")
for i in range(1, len(lines) - 1):   # umbrochene Kreisnamen zusammensetzen
    if re.match(r"^\s+(RP|BW|BY|NI|NW|HE|SH|ST|TH|SN|BB|MV)\s+\d+,\d+", lines[i]):
        lines[i] = lines[i-1].strip() + " " + lines[i+1].strip() + "   " + lines[i].strip()
for l in lines:
    m = re.match(r"^\s*(\S.*?)\s{2,}(BW|BY|BE|BB|HB|HH|HE|MV|NI|NW|RP|SL|SN|ST|SH|TH)\s+(\d+,\d+)\s+([\d.]+)\s+(\d,\d\d)\s+([\d.]+)\s*$", l)
    if m:
        n, land, anteil, adr, grad, ueber = m.groups()
        rows.append((n, land, float(anteil.replace(",", ".")), int(adr.replace(".", "")), float(grad.replace(",", ".")), int(ueber.replace(".", ""))))
check(len(rows) == 400, f"DUH: {len(rows)} Zeilen statt 400")
STADTWORT = r",\s*(Stadt|kreisfreie Stadt|Landeshauptstadt|Wissenschaftsstadt|Freie und Hansestadt|Hansestadt|documenta-Stadt|Klingenstadt|Universitätsstadt)\b.*$"
duh, offen = {}, []
for r in rows:
    n, land = r[0].replace("Oldenburg (Oldenburg)", "Oldenburg (Oldb)"), r[1]
    stadt = bool(re.search(STADTWORT, n))
    base = norm(re.sub(STADTWORT, "", n))
    c = [rs for rs, v in kreise.items() if rs[:2] == LAND[land] and norm(v["name"]) == base]
    if len(c) > 1: c = [rs for rs in c if (kreise[rs]["bez"] in ("Kreisfreie Stadt", "Stadtkreis")) == stadt]
    if len(c) == 1 and c[0] not in duh: duh[c[0]] = r
    else: offen.append(r)
rest = [rs for rs in kreise if rs not in duh]
for r in list(offen):
    b = norm(re.sub(STADTWORT, "", r[0]))
    c = [rs for rs in rest if rs[:2] == LAND[r[1]] and (norm(kreise[rs]["name"]) in b or b in norm(kreise[rs]["name"]))]
    if len(c) == 1: duh[c[0]] = r; rest.remove(c[0]); offen.remove(r)
if offen: print("OFFEN:", [(r[0], r[1]) for r in offen], "\nREST:", [(rs, kreise[rs]["name"]) for rs in rest]); sys.exit(1)
def klasse(g): return ["Sehr gering", "Gering", "Mäßig", "Hoch", "Sehr hoch", "Extrem"][min(int(g // 1.5), 5)]
# DWD CatRaRE
cnt, alle, jahre = collections.Counter(), collections.Counter(), set()
with open(dl / "w3.csv", encoding="utf-8-sig", errors="replace") as f:
    for row in csv.DictReader(f, delimiter=";"):
        if row["Country_RRmax"] != "Deutschland": continue
        ags = row["AGS_RRmax"].strip()
        if not ags.isdigit(): continue
        rs = ags.zfill(8)[:5]; rs = "16063" if rs == "16056" else rs
        jahre.add(row["Date_START"][:4]); alle[rs] += 1
        if float(row["Duration"].replace(",", ".")) <= 9: cnt[rs] += 1
unbekannt = {k: v for k, v in alle.items() if k not in kreise}
check(sum(unbekannt.values()) < 0.01 * sum(alle.values()), f"DWD: nicht zuordenbar {unbekannt}")
check(min(jahre) == "2001" and max(jahre) >= "2025", f"DWD-Zeitraum {min(jahre)}-{max(jahre)}")
# GDV Bundesland 2025
txt = (dl / "gdv.txt").read_text(); a = txt.index("ohne reine Starkregenverträge und mit sogenannten Altverträgen"); block = txt[a:a + 4000]
namen = ["Schleswig-Holstein","Hamburg","Niedersachsen","Bremen","Nordrhein-Westfalen","Hessen","Rheinland-Pfalz","Baden-Württemberg","Bayern","Saarland","Berlin","Brandenburg","Mecklenburg-Vorpommern","Sachsen","Sachsen-Anhalt","Thüringen","Deutschland"]
gdv = {}
for i, n in enumerate(namen):
    m = re.search(rf"^\s*{re.escape(n)}\d?\s+((?:\d+\s*%\s*){{13}})", block, re.M)
    check(m, "GDV-Zeile fehlt: " + n)
    gdv["DE" if n == "Deutschland" else f"{i+1:02d}"] = int(re.findall(r"\d+", m.group(1))[-1])
check(gdv["08"] == 94 and gdv["DE"] == 59, "GDV-Plausibilität")
d = {}
for rs, v in kreise.items():
    r = duh[rs]
    check(0 <= r[4] <= 9 and 0 <= r[2] <= 100, f"Wertebereich {rs}")
    d[rs] = {"n": v["name"], "a": r[2], "adr": r[3], "g": r[4], "k": klasse(r[4]), "u": r[5], "sr": cnt[rs], "se": alle[rs]}
# GDV Kreisquoten: XLSX der GDV-Kreiskarte (nur im Browser ladbar), als CSV im Repo abgelegt
with open(ROOT / "data/gdv_kreise_2024.csv", encoding="utf-8") as f:
    vq = {z["kreisschluessel"]: int(z["quote_2024_prozent"]) for z in csv.DictReader(f, delimiter=";")}
check(all(rs in vq and 0 < vq[rs] <= 100 for rs in d), "GDV-Kreisquoten unvollstaendig")
for rs in d: d[rs]["vq"] = vq[rs]
neu = {"gdv_kreis_jahr": "2024", "quellen": {"duh": "DUH Hochwasser-Check 2026 (Juli 2026)", "dwd": f"DWD {ver}, W3, 2001-{max(jahre)}", "gdv": "GDV Datenservice Naturgefahrenreport 2026, Wert 2025 vorläufig"},
       "dwd_bis": max(jahre), "kreise": d, "gdv2025": gdv}
alt = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
if {k: alt.get(k) for k in neu} != neu:
    out.write_text(json.dumps({"erzeugt": datetime.date.today().isoformat(), **neu}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("OK", len(d), "DWD Ereignisse:", sum(alle.values()), "davon <=9h:", sum(cnt.values()), "nicht zugeordnet:", sum(unbekannt.values()), unbekannt)
print(collections.Counter(v["k"] for v in d.values()))
for rs in ["08317","07131","05315","09780","16063","05113"]: print(rs, d[rs])
