#!/usr/bin/env bash
# Phase 0 preflight for metaharness.
# Verifies GPUs, arch IDs, device perms, docker, and RAM budget.
# Usage: ./preflight.sh [--report FILE]
set -uo pipefail

REPORT=""
[[ "${1:-}" == "--report" && -n "${2:-}" ]] && REPORT="$2"
OUT(){ echo -e "$1"; [[ -n "$REPORT" ]] && echo -e "$1" >> "$REPORT"; }
PASS="OK  "; FAIL="FAIL"; WARN="WARN"
FAILED=0

OUT "=== metaharness preflight — $(date -Is) — host $(hostname) ==="
OUT "kernel: $(uname -r) | $(. /etc/os-release 2>/dev/null; echo "$PRETTY_NAME")"
OUT ""

# --- 1. Required commands -------------------------------------------------
for cmd in rocm-smi rocminfo docker; do
  if command -v "$cmd" >/dev/null; then
    OUT "[$PASS] $cmd present"
  else
    OUT "[$FAIL] $cmd MISSING"; FAILED=1
  fi
done
OUT ""

# --- 2. ROCm devices ------------------------------------------------------
OUT "--- GPUs (rocm-smi product + vram) ---"
rocm-smi --showproductname --showmeminfo vram 2>/dev/null | grep -E "GPU\[.*Card Series|VRAM Total" | sed 's/^/  /' | while read -r l; do OUT "$l"; done
OUT ""

OUT "--- Architecture IDs (rocminfo) ---"
rocminfo 2>/dev/null | grep -E "^\s*(Name|Marketing Name)" | grep -E "gfx|AMD" | sed 's/^ *//;s/^/  /' | while read -r l; do OUT "$l"; done
OUT ""

# --- 3. Device nodes & permissions ----------------------------------------
for dev in /dev/kfd /dev/dri; do
  if [[ -e "$dev" ]]; then
    if [[ -r "$dev" || $(id -nG) =~ video ]]; then
      OUT "[$PASS] $dev present & user has access (group: video=$(id -nG | grep -qw video && echo yes || echo no))"
    else
      OUT "[$WARN] $dev present but user not in 'video' group — sudo usermod -aG video $USER"
    fi
  else
    OUT "[$FAIL] $dev MISSING"; FAILED=1
  fi
done
OUT ""

# --- 4. Docker -------------------------------------------------------------
if docker info >/dev/null 2>&1; then
  OUT "[$PASS] docker daemon reachable ($(docker version --format '{{.Server.Version}}'))"
else
  OUT "[$FAIL] docker daemon NOT reachable (run as root or user in docker group)"; FAILED=1
fi
OUT ""

# --- 5. VRAM / RAM headroom ------------------------------------------------
FREE_GB=$(free -g | awk '/Mem:/{print $7}')
OUT "  RAM available: ${FREE_GB} GB (need >= 16 GB for KB tier)"
[[ "$FREE_GB" -ge 16 ]] && OUT "[$PASS] RAM budget" || OUT "[$WARN] RAM below recommended budget"
OUT ""

# --- 6. In-use VRAM (other processes) -------------------------------------
BUSY_PIDS=$(rocm-smi --showpids 2>/dev/null | awk '/^[0-9]/{print $1}')
if [[ -n "$BUSY_PIDS" ]]; then
  OUT "[$WARN] GPU(s) in use by PIDs: $(echo $BUSY_PIDS | tr '\n' ' ')"
  for p in $BUSY_PIDS; do OUT "         pid $p = $(ps -o comm= -p $p 2>/dev/null || echo '?')"; done
else
  OUT "[$PASS] no processes holding VRAM"
fi
OUT ""

# --- 7. Disk ---------------------------------------------------------------
DISK_GB=$(df -BG --output=avail /var/lib/docker 2>/dev/null | tail -1 | tr -dc '0-9')
OUT "  docker storage free: ${DISK_GB:-?} GB (vLLM images are ~10-20 GB each)"
OUT ""

OUT "=== RESULT: $([[ $FAILED -eq 0 ]] && echo 'PASS — proceed to Phase 1' || echo 'FAIL — fix items above') ==="
if [[ -n "$REPORT" ]]; then echo "report written to $REPORT"; fi
exit $FAILED
