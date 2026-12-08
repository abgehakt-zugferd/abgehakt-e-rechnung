"""Betriebsabbild — Gruppe und Compose-Regeln (#64, #65).

Statische Prüfung am Dockerfile im Image; Compose-Passwörter zusätzlich in
`.githooks/wachen.sh` (Repo-Wurzel, nicht im Testcontainer).
"""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DOCKERFILE = BACKEND / "Dockerfile"
EXTRA_GROUP_GID = 2000


def test_die_gemeinsame_gruppe_traegt_die_vereinbarte_kennung():
    """§ 8 SYSTEMLANDSCHAFT: eine Gruppenkennung (GID) fuer geteilte Belegordner."""
    inhalt = DOCKERFILE.read_text(encoding="utf-8")

    assert f"EXTRA_GROUP_GID={EXTRA_GROUP_GID}" in inhalt
    assert "EXTRA_GROUP_NAME" in inhalt
    assert "usermod" in inhalt and "--groups" in inhalt


def test_prod_laeuft_nicht_als_root():
    zeilen = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    prod_user = []
    in_prod = False
    for zeile in zeilen:
        if re.match(r"\s*FROM\s+.*\s+AS\s+prod\s*$", zeile, re.IGNORECASE):
            in_prod = True
            continue
        if in_prod and re.match(r"\s*FROM\s+", zeile, re.IGNORECASE):
            break
        if in_prod and re.match(r"\s*USER\s+", zeile, re.IGNORECASE):
            prod_user.append(zeile.split()[1])

    assert prod_user and prod_user[-1] != "root"


def _apt_schritt() -> str:
    """Der RUN-Schritt der base-Stufe, der apt-get install aufruft (mit Fortsetzungszeilen)."""
    inhalt = DOCKERFILE.read_text(encoding="utf-8")
    schritte = re.findall(r"^RUN\s+(?:.*\\\n)*.*$", inhalt, re.MULTILINE)
    treffer = [s for s in schritte if "apt-get install" in s]
    assert len(treffer) == 1, treffer
    return treffer[0]


def test_apt_schritt_hebt_vorinstallierte_pakete_an():
    """Ohne upgrade bleiben Pakete des Basisabbilds (z. B. libssl3) auf dem Stand
    des gepinnten Digests, auch bei jedem Neubau. update, upgrade und install
    stehen in EINEM Schritt, damit die Paketlisten frisch sind und keine
    Zwischenschicht veraltet bleibt."""
    schritt = _apt_schritt()
    update = schritt.find("apt-get update")
    upgrade = schritt.find("apt-get upgrade -y")
    install = schritt.find("apt-get install")
    assert update != -1 and upgrade != -1, schritt
    assert update < upgrade < install, schritt
