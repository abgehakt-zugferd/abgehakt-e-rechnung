#!/bin/sh
# Prueft das Verhalten des Bootstrap-Blocks in pre-push: $Q muss Repo-Wurzel
# sein (cd/pwd -P), PIPAUDIT_PRUEFER aus der Umgebung wird nie benutzt.
# Attrappen-Quelle und Spur wie test_gleichlauf_tor.sh (pre_push_testhilfe.sh).
# E/F zeigen nur, dass IRGENDEIN Trap den Temp-Ordner (PIPAUDIT_TMP) raeumt,
# auch bei Exit 1 — auch der v1-Hook mit Trap im Block besteht sie. Die
# v2-Form (Block 1:1, Trap vor dem Marker) misst gleichlauf.py --alle in der
# Quelle, sobald kopien.txt fuer abgehakt die Spalte 5 traegt.

set -u
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY \
      GIT_COMMON_DIR GIT_NAMESPACE GIT_QUARANTINE_PATH

hier=$(cd "$(dirname "$0")" && pwd)
. "$hier/pre_push_testhilfe.sh"
fehl=0
zahl=0
leer=0000000000000000000000000000000000000000

werkstatt_anlegen gleichlauf-bootstrap

# $1 Name  $2 Repo  $3 Q  $4 Schalter (leer=unset)  $5 erw_rc
# $6 Wortlaut  $7 env-Extra (leer=keins; sonst KEY=VAL)  $8 Spur-Datei die
# NICHT existieren darf (leer=argv.txt)
fall() {
    name=$1
    repo=$2
    q=$3
    schalter=$4
    erw_rc=$5
    wortlaut=$6
    env_extra=${7:-}
    spur_verboten=${8:-"$werkstatt/argv.txt"}
    zahl=$((zahl + 1))
    if [ -n "$schalter" ]; then
        git -C "$repo" config --local pipaudit.gleichlauf "$schalter"
    else
        git -C "$repo" config --local --unset-all pipaudit.gleichlauf 2>/dev/null || true
    fi
    sha=$(git -C "$repo" rev-parse HEAD)
    refzeilen=$(printf 'refs/heads/main %s refs/heads/main %s\n' "$sha" "$leer")
    rm -f "$werkstatt/spur.datenwache" "$werkstatt/spur.stand" \
        "$werkstatt/argv.txt" "$werkstatt/arbeitsbaum-lief.txt" \
        "$werkstatt/env-pruefer.spur"
    aus="$werkstatt/$name.aus"
    set -- env "PIPAUDIT_QUELLE=$q"
    if [ -n "$env_extra" ]; then
        set -- env "PIPAUDIT_QUELLE=$q" "$env_extra"
    fi
    ( cd "$repo" && printf '%s\n' "$refzeilen" \
        | "$@" bash .githooks/pre-push origin unused-url ) >"$aus" 2>&1
    rc=$?
    ok=1
    [ "$rc" -eq "$erw_rc" ] || ok=0
    grep -qF -- "$wortlaut" "$aus" || ok=0
    [ ! -e "$spur_verboten" ] || ok=0
    [ ! -e "$werkstatt/arbeitsbaum-lief.txt" ] || ok=0
    if [ "$ok" -eq 1 ]; then
        echo "gruen $name"
    else
        echo "ROT  $name: rc=$rc (erwartet $erw_rc)" >&2
        [ ! -e "$spur_verboten" ] || echo "      Spur unerwartet: $spur_verboten" >&2
        sed 's/^/      /' "$aus" | tail -30 >&2
        fehl=1
    fi
}

# Kein pipaudit.* unter $1 (eigenes TMPDIR des Falls).
kein_pipaudit_rest() {
    rest=$(find "$1" -maxdepth 1 -name 'pipaudit.*' 2>/dev/null | wc -l | tr -d ' ')
    [ "$rest" -eq 0 ]
}

repo=$(gleichlauf_repo_anlegen)
repo_phys=$(cd "$repo" && pwd -P)

saat=$(quelle_anlegen "$werkstatt/hauptquelle")
schreib_attrappe "$saat" 0
q_wurzel=$(q_klonieren "$werkstatt/hauptquelle/origin.git" "$werkstatt/q-klon")
q_leer=$(mktemp -d "$werkstatt/q-leer.XXXXXX")
q_leer=$(cd "$q_leer" && pwd -P)

# Unterordner eines Git-Repos (nicht Wurzel): alt genug fuer git -C, neu nicht.
mkdir -p "$q_wurzel/unter/ordner"
q_unter="$q_wurzel/unter/ordner"

# A) Unterordner, ohne Schalter: WARNUNG, Exit 0, Attrappe nie gerufen.
fall A_unterordner_warnung_ohne_schalter "$repo" "$q_unter" "" 0 \
    "WARNUNG: Gleichlauf NICHT GEMESSEN"

# B) Unterordner, pipaudit.gleichlauf=pflicht: ROT, Exit ungleich 0.
fall B_unterordner_pflicht_ist_rot "$repo" "$q_unter" "pflicht" 1 \
    "ROT: Gleichlauf NICHT GEMESSEN: kein claude-global-skills-Checkout"

# C) PIPAUDIT_PRUEFER aus Umgebung, $Q kein Git-Repo: Skript nie gerufen.
env_skript="$werkstatt/env-pruefer.sh"
cat > "$env_skript" <<ENV
#!/bin/sh
echo "env-pruefer $*" >> "$werkstatt/env-pruefer.spur"
exit 0
ENV
chmod +x "$env_skript"
fall C_env_pruefer_wird_nie_benutzt "$repo" "$q_leer" "" 0 \
    "WARNUNG: Gleichlauf NICHT GEMESSEN" \
    "PIPAUDIT_PRUEFER=$env_skript" \
    "$werkstatt/env-pruefer.spur"

# D) $Q ist Symlink auf die Wurzel der Attrappen-Quelle: gemessen, einmal --push.
q_link="$werkstatt/q-als-symlink"
ln -s "$q_wurzel" "$q_link"
zahl=$((zahl + 1))
git -C "$repo" config --local --unset-all pipaudit.gleichlauf 2>/dev/null || true
sha=$(git -C "$repo" rev-parse HEAD)
refzeilen=$(printf 'refs/heads/main %s refs/heads/main %s\n' "$sha" "$leer")
rm -f "$werkstatt/spur.datenwache" "$werkstatt/spur.stand" \
    "$werkstatt/argv.txt" "$werkstatt/arbeitsbaum-lief.txt"
aus="$werkstatt/D_symlink_wurzel.aus"
( cd "$repo" && printf '%s\n' "$refzeilen" \
    | env "PIPAUDIT_QUELLE=$q_link" bash .githooks/pre-push origin unused-url ) \
    >"$aus" 2>&1
rc=$?
ok=1
[ "$rc" -eq 0 ] || ok=0
[ -f "$werkstatt/argv.txt" ] || ok=0
[ ! -e "$werkstatt/arbeitsbaum-lief.txt" ] || ok=0
if [ -f "$werkstatt/argv.txt" ]; then
    [ "$(wc -l < "$werkstatt/argv.txt" | tr -d ' ')" -eq 1 ] || ok=0
    argv_felder_ok "$(sed -n '1p' "$werkstatt/argv.txt")" "$sha" \
        "$repo_phys" "$q_wurzel" || ok=0
fi
if [ "$ok" -eq 1 ]; then
    echo "gruen D_symlink_wurzel_misst"
else
    echo "ROT  D_symlink_wurzel_misst: rc=$rc argv=$(cat "$werkstatt/argv.txt" 2>/dev/null)" >&2
    sed 's/^/      /' "$aus" | tail -30 >&2
    fehl=1
fi

# E) Quelle ohne gleichlauf.py: Exit 1, Temp-Ordner trotz Abbruch geraeumt.
saat_ohne=$(quelle_anlegen "$werkstatt/quelle-ohne")
mkdir -p "$saat_ohne/pip-audit-auswerter"
printf 'ohne-pruefer\n' > "$saat_ohne/pip-audit-auswerter/README"
git -C "$saat_ohne" add pip-audit-auswerter/README
git -C "$saat_ohne" commit -qm "ohne gleichlauf.py"
git -C "$saat_ohne" push -q -f origin main
q_ohne=$(q_klonieren "$werkstatt/quelle-ohne/origin.git" "$werkstatt/q-ohne")
tmpdir_e=$(mktemp -d "$werkstatt/tmpdir-e.XXXXXX")
zahl=$((zahl + 1))
git -C "$repo" config --local --unset-all pipaudit.gleichlauf 2>/dev/null || true
sha=$(git -C "$repo" rev-parse HEAD)
refzeilen=$(printf 'refs/heads/main %s refs/heads/main %s\n' "$sha" "$leer")
rm -f "$werkstatt/spur.datenwache" "$werkstatt/spur.stand" \
    "$werkstatt/argv.txt" "$werkstatt/arbeitsbaum-lief.txt"
aus="$werkstatt/E_ohne_pruefer.aus"
( cd "$repo" && printf '%s\n' "$refzeilen" \
    | env "TMPDIR=$tmpdir_e" "PIPAUDIT_QUELLE=$q_ohne" \
        bash .githooks/pre-push origin unused-url ) >"$aus" 2>&1
rc=$?
ok=1
[ "$rc" -ne 0 ] || ok=0
grep -qF -- "kein pip-audit-auswerter auf origin/main" "$aus" || ok=0
kein_pipaudit_rest "$tmpdir_e" || ok=0
if [ "$ok" -eq 1 ]; then
    echo "gruen E_ohne_pruefer_raeumt_tmp"
else
    echo "ROT  E_ohne_pruefer_raeumt_tmp: rc=$rc rest=$(find "$tmpdir_e" -maxdepth 1 -name 'pipaudit.*' 2>/dev/null)" >&2
    sed 's/^/      /' "$aus" | tail -30 >&2
    fehl=1
fi

# F) Gelungener Lauf wie D: gemessen und kein pipaudit.* uebrig.
tmpdir_f=$(mktemp -d "$werkstatt/tmpdir-f.XXXXXX")
zahl=$((zahl + 1))
git -C "$repo" config --local --unset-all pipaudit.gleichlauf 2>/dev/null || true
sha=$(git -C "$repo" rev-parse HEAD)
refzeilen=$(printf 'refs/heads/main %s refs/heads/main %s\n' "$sha" "$leer")
rm -f "$werkstatt/spur.datenwache" "$werkstatt/spur.stand" \
    "$werkstatt/argv.txt" "$werkstatt/arbeitsbaum-lief.txt"
aus="$werkstatt/F_erfolg_raeumt_tmp.aus"
( cd "$repo" && printf '%s\n' "$refzeilen" \
    | env "TMPDIR=$tmpdir_f" "PIPAUDIT_QUELLE=$q_link" \
        bash .githooks/pre-push origin unused-url ) >"$aus" 2>&1
rc=$?
ok=1
[ "$rc" -eq 0 ] || ok=0
[ -f "$werkstatt/argv.txt" ] || ok=0
[ ! -e "$werkstatt/arbeitsbaum-lief.txt" ] || ok=0
if [ -f "$werkstatt/argv.txt" ]; then
    [ "$(wc -l < "$werkstatt/argv.txt" | tr -d ' ')" -eq 1 ] || ok=0
    argv_felder_ok "$(sed -n '1p' "$werkstatt/argv.txt")" "$sha" \
        "$repo_phys" "$q_wurzel" || ok=0
fi
kein_pipaudit_rest "$tmpdir_f" || ok=0
if [ "$ok" -eq 1 ]; then
    echo "gruen F_erfolg_raeumt_tmp"
else
    echo "ROT  F_erfolg_raeumt_tmp: rc=$rc rest=$(find "$tmpdir_f" -maxdepth 1 -name 'pipaudit.*' 2>/dev/null)" >&2
    sed 's/^/      /' "$aus" | tail -30 >&2
    fehl=1
fi

[ "$fehl" -eq 0 ] && echo "test_gleichlauf_bootstrap: alle gruen ($zahl Faelle)"
exit "$fehl"
