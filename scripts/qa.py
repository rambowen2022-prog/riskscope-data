#!/usr/bin/env python3
"""Taegliche Qualitaetssicherung von riskscope.de (nur lesend). Exit 1 = Fehler, GitHub meldet den Lauf."""
import datetime, json, sys, urllib.request
B = "https://riskscope.de"; fehler = []
def get(p):
    with urllib.request.urlopen(urllib.request.Request(B + p, headers={"User-Agent": "riskscope-qa python"}), timeout=120) as r:
        return r.read().decode()
for p in ["/", "/trockenheit", "/hochwasser", "/immobilienrisiko?plz=20249", "/starkregen-check", "/objektrisiko-score", "/risiko-hotspots", "/impressum", "/datenschutz"]:
    try:
        t = get(p)
        for verboten in ["Eskalation", "Kombinationsrisiko", "431 Kreise", "401 Kreise"]:
            if verboten in t: fehler.append(f"{p}: enthaelt '{verboten}'")
    except Exception as e: fehler.append(f"{p}: {e}")
try:
    q = json.loads(get("/qa"))
    fehler += [f"/qa: {k}" for k, v in q["pruefungen"].items() if not v]
except Exception as e: fehler.append(f"/qa: {e}")
print("\n".join(fehler) or "QS bestanden"); sys.exit(1 if fehler else 0)
