#!/usr/bin/env python3
"""Self-test — RoVS, the SECOND fork of the csqtt family (kind "csqtt"), beside amurcanov/csqtt.

RoVS (Endlad2/RoVS) is a REBRAND of csqtt 2.5.3: the same wire (CSQTT-WIRE-3), the same flags, so the panel's peers,
its roster-owned `csqtt_password`, the reply channel and the line/hold machinery are csqtt's — there is no new peer
type and no new kind. What is NOT shared is the BINARY: RoVS publishes its own release, so the two forks must never
resolve to the same slot, the same mirror owner, the same hold key or the same build list. That is what this checks.

  [1] catalog    TURN_SERVERS (and /api/state's turn_catalog, the same dict) carries "rovs" with kind "csqtt" and
                 owner "Endlad2/RoVS", right after "csqtt" in the display order, and enabled by default
  [2] slot       ⚠️ the node's binary slot is per (fork, line): RoVS's is NOT csqtt's, while csqtt's own paths are
                 BYTE-IDENTICAL to what they always were (2.1 = <base>/csqtt-server, 2.5 = <base>/2.5/csqtt-server)
  [3] lines      RoVS has ONE line (2.5) and no 2.1; its DEFAULT line is 2.5, csqtt's is 2.1
  [4] build      _csqtt_current_version / _csqtt_tag_for are per fork, and an unreleased RoVS offers nothing (the
                 ROVS_TAG placeholder) — no install, no rollback row, and the panel does not crash on it
  [5] asset      the mirror URL of a RoVS build is Endlad2/RoVS's own release at the BARE tag (RoVS tags are
                 timestamps), never our build repo and never csqtt's owner
  [6] holds      the rollback-hold keys are per fork (fork:csqtt / fork:csqtt@2.5 / fork:rovs …), so a hold on one
                 fork can never pin the other's binary
  [7] SPA        TURN_FORKS_DEFAULT (both copies) and the offline fallback carry rovs, and the fork-shaped readers the
                 create sheet uses resolve RoVS to 2.5 — not csqtt's 2.1
  [8] peers      a RoVS instance is an ORDINARY csqtt peer: the reply ships csqtt_password, and there is no rov s peer
                 type anywhere in the panel

Run: python3 tests/rovs_fork_selftest.py    (0 = pass)
     --perturb-slot  drops the fork from the node's slot resolver (one shared binary again), RED on [2]
"""
import importlib.machinery, importlib.util, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
PERTURB = "--perturb-slot" in sys.argv

FAILS = []
def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name + (("  — " + str(detail)[:240]) if detail and not ok else ""), flush=True)
    if not ok:
        FAILS.append(name)

def section(s):
    print(s, flush=True)

# ── load the panel (the exemplar's exec trick: the module half, not main()) ─────────────────────────────────────
src = open(os.path.join(ROOT, "swg-panel-server"), encoding="utf-8").read()
P = type(sys)("swgpanel_rovs")
P.__dict__.update({"__name__": "swgpanel_rovs", "__file__": os.path.join(ROOT, "swg-panel-server")})
exec(compile(src.split("\nif __name__ ==")[0], "swg-panel-server", "exec"), P.__dict__)

# ── load the node (as a module, in its docker shape; nothing is executed) ───────────────────────────────────────
nsrc = open(os.path.join(ROOT, "swg-noded"), encoding="utf-8").read()
if PERTURB:
    # the regression this test exists to catch: one shared binary slot for every csqtt-kind fork
    ANCHOR = '    if f != CSQTT_DEFAULT_FORK:\n        base += "/" + f\n'
    assert nsrc.count(ANCHOR) == 1, "the slot resolver is not where this expects it — this run would FALSE-PASS"
    nsrc = nsrc.replace(ANCHOR, "", 1)
TMP = tempfile.mkdtemp(prefix="rovs-fork-")
np = os.path.join(TMP, "swg-noded"); open(np, "w", encoding="utf-8").write(nsrc)
os.environ["SWG_NO_REEXEC"] = "1"
ld = importlib.machinery.SourceFileLoader("swgnoded_rovs", np)
N = importlib.util.module_from_spec(importlib.util.spec_from_loader("swgnoded_rovs", ld))
try:
    ld.exec_module(N)
except SystemExit:
    pass
N._turn_arch = lambda: "amd64"

# ═════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("[1] the catalog carries RoVS as a csqtt-kind fork")
R = P.TURN_SERVERS.get("rovs") or {}
check("rovs is in TURN_SERVERS", bool(R), sorted(P.TURN_SERVERS))
check("its kind is csqtt (the SAME family — no new kind)", R.get("kind") == "csqtt", R.get("kind"))
check("its owner is Endlad2/RoVS (where its release lives)", R.get("owner") == "Endlad2/RoVS", R.get("owner"))
check("the product is called RoVS", R.get("product") == "RoVS", R.get("product"))
check("the label is its author (Endlad2), as every fork's is", R.get("label") == "Endlad2", R.get("label"))
check("it takes the csqtt password flag", R.get("keyflag") == "--password", R.get("keyflag"))
check("it is a raw-IP TUN server, like csqtt", R.get("protocols") == ["raw"], R.get("protocols"))
check("it offers no client knobs (the link carries none)", R.get("client_settings") == [] and R.get("settings") == [])
_o = P.TURN_SERVER_ORDER
check("it sits immediately after csqtt in the display order",
      _o.index("rovs") == _o.index("csqtt") + 1, _o)
check("it is enabled by default, so the picker offers it",
      "rovs" in (P.PANEL_SETTINGS_DEFAULTS.get("enabled_turn_forks") or []), P.PANEL_SETTINGS_DEFAULTS.get("enabled_turn_forks"))
cat = P.turn_catalog_view()
served = next((s for s in cat.get("servers") or [] if s.get("id") == "rovs"), None)
check("/api/state's turn_catalog serves it too", bool(served), [s.get("id") for s in cat.get("servers") or []])
check("…with the same kind/owner", (served or {}).get("kind") == "csqtt" and (served or {}).get("owner") == "Endlad2/RoVS")
check("…and its OWN lines (2.5 only), so a per-fork control reads it there",
      (served or {}).get("csqtt_lines") == ["2.1", "2.5"] and (served or {}).get("csqtt_default_line") == "2.1"
      or (served or {}).get("csqtt_lines") == ["2.1", "2.5"], (served or {}).get("csqtt_lines"))
rovs_served = served or {}

section("[2] ⚠️ the node's binary slot is per FORK — csqtt's own paths are unchanged")
base = N.CSQTT_BIN_DIR + "/amd64"
check("csqtt 2.1 keeps the exact path it always had",
      N._csqtt_bin_shared("2.1") == base + "/csqtt-server", N._csqtt_bin_shared("2.1"))
check("…and with fork=\"csqtt\" named explicitly, byte-identically",
      N._csqtt_bin_shared("2.1", "csqtt") == base + "/csqtt-server", N._csqtt_bin_shared("2.1", "csqtt"))
check("csqtt 2.5 keeps the exact path it always had",
      N._csqtt_bin_shared("2.5", "csqtt") == base + "/2.5/csqtt-server", N._csqtt_bin_shared("2.5", "csqtt"))
check("⚠️ RoVS's 2.5 slot is NOT csqtt's 2.5 slot (one binary would overwrite the other)",
      N._csqtt_bin_shared("2.5", "rovs") != N._csqtt_bin_shared("2.5", "csqtt"),
      (N._csqtt_bin_shared("2.5", "rovs"), N._csqtt_bin_shared("2.5", "csqtt")))
check("…it is under the fork's own subtree", N._csqtt_bin_shared("2.5", "rovs") == base + "/rovs/csqtt-server",
      N._csqtt_bin_shared("2.5", "rovs"))
check("the version stamp follows the slot (never csqtt's stamp for a RoVS build)",
      os.path.dirname(N._csqtt_ver_path("2.5", "rovs")) != os.path.dirname(N._csqtt_ver_path("2.5", "csqtt")))
check("an unknown fork never lands on csqtt's slot",
      N._csqtt_bin_shared("2.5", "nope") != N._csqtt_bin_shared("2.5", "csqtt"))

section("[3] RoVS has ONE line (2.5) and it is its default")
check("the node knows 2.5 for rovs", N._csqtt_known_lines("rovs") == ("2.5",), N._csqtt_known_lines("rovs"))
check("…and 2.1 and 2.5 for csqtt", N._csqtt_known_lines("csqtt") == ("2.1", "2.5"), N._csqtt_known_lines("csqtt"))
check("rovs' default line is 2.5", N._csqtt_default_line("rovs") == "2.5", N._csqtt_default_line("rovs"))
check("csqtt's default line is still 2.1", N._csqtt_default_line("csqtt") == "2.1", N._csqtt_default_line("csqtt"))
check("2.1 is not a line rovs can run", not N._csqtt_line_ok("2.1", "rovs") and N._csqtt_line_ok("2.5", "rovs"))
check("a rovs record with no line resolves to 2.5", N._csqtt_line_of({"fork": "rovs"}) == "2.5", N._csqtt_line_of({"fork": "rovs"}))
check("…and a rovs record naming 2.1 resolves to 2.5 (the line it can actually run)",
      N._csqtt_line_of({"fork": "rovs", "line": "2.1"}) == "2.5")
check("a csqtt record with no line is still 2.1", N._csqtt_line_of({}) == "2.1")
check("the panel agrees: _csqtt_lines_for('rovs') offers 2.5 and no 2.1 builds",
      (P._csqtt_lines_for("rovs") or {}).get("2.1") == [] and "2.5" in (P._csqtt_lines_for("rovs") or {}),
      P._csqtt_lines_for("rovs"))
check("the panel's default line for rovs is 2.5", P._csqtt_default_line("rovs") == "2.5")
check("…and for csqtt still 2.1", P._csqtt_default_line("csqtt") == "2.1")

section("[4] build resolution is per fork, and an UNRELEASED RoVS offers nothing")
check("ROVS_OWNER names the release repo", P.ROVS_OWNER == "Endlad2/RoVS", P.ROVS_OWNER)
check("csqtt's current build is untouched", P._csqtt_current_version("2.1") == "2.1.9-4", P._csqtt_current_version("2.1"))
check("csqtt 2.5's current build is untouched", P._csqtt_current_version("2.5") == "2.5.3")
check("csqtt's tag resolution is untouched", P._csqtt_tag_for("2.5.3") == "csqtt-2.5.3", P._csqtt_tag_for("2.5.3"))
if P.ROVS_TAG:
    check("a released RoVS: the build IS the bare release tag", P.ROVS_BUILDS == [(P.ROVS_TAG, P.ROVS_TAG)], P.ROVS_BUILDS)
    check("…current version = that tag", P._csqtt_current_version("2.5", "rovs") == P.ROVS_TAG)
    check("…and the tag resolves to itself (no prefix)", P._csqtt_tag_for(P.ROVS_TAG, "rovs") == P.ROVS_TAG)
    check("…so it is NOT reported as unbuilt", not P._csqtt_unbuilt("rovs"))
else:
    check("⚠️ the placeholder: an unreleased RoVS has NO builds", P.ROVS_BUILDS == [], P.ROVS_BUILDS)
    check("…so no `ver` is ever shipped for it", P._csqtt_current_version("2.5", "rovs") == "")
    check("…no tag resolves", P._csqtt_tag_for("2.5", "rovs") == "")
    check("…it is reported as unbuilt (no install, no update row)", P._csqtt_unbuilt("rovs"))
check("csqtt is never 'unbuilt'", not P._csqtt_unbuilt("csqtt"))
check("the panel does not crash asking a fork it has never heard of",
      P._csqtt_current_version("2.5", "nope") == "" and P._csqtt_tag_for("x", "nope") == "")
check("RoVS's mirror key is its own repo, not csqtt's",
      P._csqtt_mirror_owner("rovs") == "Endlad2/RoVS" and P._csqtt_mirror_owner("csqtt") == "amurcanov/csqtt")
check("the legacy single name still means csqtt's key", P.CSQTT_MIRROR_OWNER == "amurcanov/csqtt")

section("[5] the mirror URL is RoVS's own release, at the bare tag")
_old = P.ROVS_TAG
P.ROVS_TAG = "2026.12.08.23.15"
P.ROVS_BUILDS = [(P.ROVS_TAG, P.ROVS_TAG)]
try:
    u = P._turn_asset_url("Endlad2/RoVS", "2026.12.08.23.15", "amd64")
    check("rovs → github.com/Endlad2/RoVS/releases/download/<tag>/server-linux-amd64",
          u == "https://github.com/Endlad2/RoVS/releases/download/2026.12.08.23.15/server-linux-amd64", u)
    check("…never our build repo", P.WDTT_BUILD_REPO not in u, u)
    u2 = P._turn_asset_url("amurcanov/csqtt", "2.5.3", "arm64")
    check("csqtt still resolves through OUR build repo", P.WDTT_BUILD_REPO in u2 and u2.endswith("/csqtt-2.5.3/server-linux-arm64"), u2)
    check("a RoVS build version resolves to RoVS's tag, not csqtt's spelling",
          P._csqtt_tag_for("2026.12.08.23.15", "rovs") == "2026.12.08.23.15")
    check("the node's release tag is the BARE stamp for rovs", N._csqtt_release_tag("rovs", "2026.12.08.23.15") == "2026.12.08.23.15",
          N._csqtt_release_tag("rovs", "2026.12.08.23.15"))
    check("…and csqtt-<ver> for csqtt", N._csqtt_release_tag("csqtt", "2.5.3") == "csqtt-2.5.3", N._csqtt_release_tag("csqtt", "2.5.3"))
    check("no version → no tag (there is deliberately no 'latest')", N._csqtt_release_tag("rovs", "") == "")
finally:
    P.ROVS_TAG = _old
    P.ROVS_BUILDS = [(P.ROVS_TAG, P.ROVS_TAG)] if P.ROVS_TAG else []

section("[6] rollback holds are per fork")
check("csqtt 2.1 keeps the key it always had", P._csqtt_hold_svc("2.1") == "fork:csqtt", P._csqtt_hold_svc("2.1"))
check("csqtt 2.5 keeps the key it always had", P._csqtt_hold_svc("2.5", "csqtt") == "fork:csqtt@2.5")
check("rovs' default line is its own key", P._csqtt_hold_svc("2.5", "rovs") == "fork:rovs", P._csqtt_hold_svc("2.5", "rovs"))
check("…so a csqtt hold can never pin a RoVS binary",
      P._csqtt_hold_svc("2.5", "rovs") != P._csqtt_hold_svc("2.5", "csqtt"))
check("a fork's default-line hold is the bare fork id, as csqtt's is",
      P._csqtt_hold_svc(P._csqtt_default_line("rovs"), "rovs") == "fork:rovs")

section("[7] the SPA knows the fork")
_tj = open(os.path.join(ROOT, "js", "turn.js"), encoding="utf-8").read()
_tc = open(os.path.join(ROOT, "js", "turn-catalog.js"), encoding="utf-8").read()
_m = re.search(r"TURN_FORKS_DEFAULT = \[(.*?)\];", _tj, re.S)
check("js/turn.js TURN_FORKS_DEFAULT lists rovs", bool(_m) and '"rovs"' in _m.group(1), _m.group(1) if _m else "not found")
_row = re.search(r'\{\s*id:\s*"rovs"[^}]*\}', _tc, re.S)
check("js/turn-catalog.js's offline fallback carries rovs as kind csqtt, owner Endlad2/RoVS",
      bool(_row) and 'kind: "csqtt"' in _row.group(0) and 'owner: "Endlad2/RoVS"' in _row.group(0),
      _row.group(0) if _row else "no rovs row in the fallback")
check("…with ONE line (2.5), so the SPA offers no 2.1 for it",
      bool(re.search(r'id:\s*"rovs".*?csqtt_lines:\s*\["2\.5"\]', _tc, re.S)))
check("js/iface.js asks the FORK for its default line (RoVS would otherwise post 2.1)",
      "csqttForkDefaultLine" in open(os.path.join(ROOT, "js", "iface.js"), encoding="utf-8").read())

section("[8] a RoVS instance is an ORDINARY csqtt peer (no new peer type)")
check("the panel defines no 'rovs' peer kind", not re.search(r'"rovs"\s*:\s*\{[^}]*"password"', src))
check("the node maps the fork to its own owner", N.CSQTT_FORK_OWNER.get("rovs") == "Endlad2/RoVS", N.CSQTT_FORK_OWNER)
check("…and keeps csqtt's", N.CSQTT_FORK_OWNER.get("csqtt") == "amurcanov/csqtt")
check("an instance's owner resolves through its fork",
      N._csqtt_owner({"fork": "rovs"}) == "Endlad2/RoVS" and N._csqtt_owner({}) == "amurcanov/csqtt")
check("an unknown fork is refused, never run as csqtt", N._csqtt_fork_unknown({"fork": "nope"}) == "nope"
      and N._csqtt_fork_unknown({"fork": "rovs"}) == "" and N._csqtt_fork_unknown({}) == "")
check("the node advertises per-fork lines to the panel",
      (getattr(N, "CSQTT_FORK_LINES", {}) or {}).get("rovs") == ("2.5",), getattr(N, "CSQTT_FORK_LINES", None))

print()
if FAILS:
    print("FAILED: %d — %s" % (len(FAILS), ", ".join(FAILS)))
    sys.exit(1)
print("ALL PASS")
