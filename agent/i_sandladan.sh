#!/bin/sh
# Körs inne i sandlådan av agent/start.sh, som första kommando i en autonom session
# (beslut R6). Förbereder sessionens egen katalog för Claude Code och startar Claude Code.
#
# Katalogen är ny för varje session. Utan förberedelsen frågar Claude Code tre saker innan
# sessionen kommer igång, och den första kräver en värd som inte står på nätverkslistan:
#   1. Välkomstdialogen, som kontrollerar anslutningen mot platform.claude.com.
#   2. Frågan om att lita på mappen. Ägaren har valt worktreen genom att starta sessionen.
#      Huvudklonen betros också, eftersom Claude Code räknar subagenternas definitioner som
#      komna därifrån och annars inte kör rollernas egna hooks (beslut R3). Filen
#      skrivs av agentskydd.py betrodda, som tar fram huvudklonen med git. Går det inte,
#      startar ingen session.
#   3. Frågan om projektets MCP-servrar. CodeScene-MCP:n fungerar inte i sandlådan,
#      så sessionen körs utan MCP-servrar.
#
# Hookarna som är sessionens policy kopplas in här, från klonen av main som det här skriptet
# körs från, inte från worktreen. PreToolUse-hooken (scripts/agentskydd.py) prövar varje
# verktygsanrop, och Stop-hooken (scripts/agentstopp.py) kör make check när sessionen
# vill sluta. Besluten skrivs
# i revisionsspåret, en fil i sessionens egen katalog, bredvid CLAUDE_CONFIG_DIR och utanför
# worktreen. Sökvägen står i hookkommandona, inte i miljön. Inställningarna ges med --settings,
# som går före alla inställningsfiler. --setting-sources project gör att sessionens egna
# användarinställningar (settings.json i CLAUDE_CONFIG_DIR, som sessionen kan skriva) inte
# läses alls. CLAUDE.md och subagenterna i .claude/ läses fortfarande. Går inställningarna
# inte att skapa, startar ingen session.
#
# Argumenten skickas vidare till claude och står före flaggorna, eftersom --mcp-config annars
# läser uppgiftens text som ett av sina värden.
set -eu

REGLER="$(cd "$(dirname "$0")/.." && pwd -P)"

# Skydden körs med den fasta tolken och -E -s (beslut R1). Versionen står bara i klonens
# .python-version (R1 punkt 4) och ska ha formatet 3.NN eller 3.NN.N med bara ASCII-siffror,
# så att filen inte kan peka tolken någon annanstans. Sökvägen använder bara 3.NN. Saknas
# filen eller tolken startar ingen session. Som i scripts/agentprojekt.py godtas högst ett
# radslut sist: x:et hindrar att $(...) tar bort fler, och ett tas bort här. $(...) tar också
# bort NUL-tecken, så filens storlek ska vara lika med det som lästes.
RADSLUT='
'
VERSIONSFIL="${REGLER}/.python-version"
INNEHALL="$(cat "${VERSIONSFIL}" 2>/dev/null; echo x)"
INNEHALL="${INNEHALL%x}"
PYTHONVERSION="${INNEHALL%"${RADSLUT}"}"
fel_format() {
  echo "i_sandladan: .python-version saknas eller har inte formatet 3.NN eller 3.NN.N (R1)." >&2
  exit 1
}
# Rättelsedelen efter 3.NN, tom när filen bara har 3.NN.
RATTELSEN="${PYTHONVERSION#3.[0-9][0-9]}"
case "${PYTHONVERSION}" in
3.[0-9][0-9] | 3.[0-9][0-9].*) ;;
*) fel_format ;;
esac
case "${RATTELSEN}" in
. | .*[!0-9]*) fel_format ;;
esac
[ "$(($(wc -c <"${VERSIONSFIL}")))" -eq "${#INNEHALL}" ] || fel_format
PYTHONVERSION="${PYTHONVERSION%"${RATTELSEN}"}"
TOLKEN="/opt/homebrew/bin/python${PYTHONVERSION}"
if [ ! -x "${TOLKEN}" ]; then
  echo "i_sandladan: ${TOLKEN} saknas. Installera med: brew install python@${PYTHONVERSION} (docs/autonomt.md)" >&2
  exit 1
fi

REVISIONSSPAR="$(dirname "${CLAUDE_CONFIG_DIR}")/revisionsspar.jsonl"
INSTALLNINGAR="$("${TOLKEN}" -E -s "${REGLER}/scripts/agentskydd.py" installningar "${PWD}" "${REVISIONSSPAR}")"
[ -n "${INSTALLNINGAR}" ] || exit 1

BETRODDA="$("${TOLKEN}" -E -s "${REGLER}/scripts/agentskydd.py" betrodda "${PWD}")"
[ -n "${BETRODDA}" ] || exit 1

mkdir -p "${CLAUDE_CONFIG_DIR}"
printf '%s\n' "${BETRODDA}" >"${CLAUDE_CONFIG_DIR}/.claude.json"

exec claude --permission-mode auto "$@" --setting-sources project --settings "${INSTALLNINGAR}" \
  --strict-mcp-config --mcp-config '{"mcpServers":{}}'
