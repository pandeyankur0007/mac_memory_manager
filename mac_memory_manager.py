#!/usr/bin/env python3
"""
Mac Memory Manager for Developers
Monitors memory usage and kills/warns about heavy processes.
Targets: Chrome tabs, Android Studio, emulators, and background daemons.

Usage:
    python3 mac_memory_manager.py           # Show report
    python3 mac_memory_manager.py --watch   # Live monitor (refreshes every 10s)
    python3 mac_memory_manager.py --clean   # Auto-clean safe background processes
"""

import subprocess
import sys
import time
import argparse
from dataclasses import dataclass
from typing import List


# ── Config ────────────────────────────────────────────────────────────────────

WARN_THRESHOLD_MB = 200       # Warn if a process uses more than this
CRITICAL_THRESHOLD_MB = 500   # Critical alert above this
REFRESH_INTERVAL = 10         # Seconds between updates in --watch mode

# Processes safe to kill when --clean is used (background / non-critical)
SAFE_TO_KILL = [
    "duetexpertd",         # Duet Display – your #1 silent CPU hog
    "photoanalysisd",      # Photos background analysis
    "mediaanalysisd",      # Media indexing
    "mediaanalysisd-access",
    "suggestd",            # Siri suggestions
    "siriinferenced",
    "siriknowledged",
    "spotlightknowledged.updater",
    "BiomeAgent",          # Usage telemetry
    "routined",            # Location routine learning
    "remindd",             # Reminders daemon (restarts automatically)
    "amsengagementd",      # App Store engagement tracking
]

# Process name fragments to group together in the report
GROUPS = {
    "Chrome":         "Google Chrome",
    "Android Studio": "Android Studio",
    "Emulator":       "qemu",           # Android emulator process
    "Spotlight":      ["Spotlight", "corespotlightd", "mds"],
    "Siri / AI":      ["siri", "assistant", "intelligence"],
    "iCloud":         ["cloud", "bird", "fileproviderd"],
}


# ── Data ──────────────────────────────────────────────────────────────────────

@dataclass
class Process:
    pid: int
    name: str
    mem_mb: float
    cpu: float


# ── Core functions ────────────────────────────────────────────────────────────

def get_processes() -> List[Process]:
    """Fetch all user processes via ps."""
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid,rss,pcpu,comm"],
            text=True
        )
    except subprocess.CalledProcessError:
        return []

    procs = []
    for line in out.strip().splitlines()[1:]:
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        try:
            pid  = int(parts[0])
            mem  = int(parts[1]) / 1024        # KB → MB
            cpu  = float(parts[2])
            name = parts[3].strip().split("/")[-1]  # basename only
            procs.append(Process(pid, name, mem, cpu))
        except ValueError:
            continue
    return procs


def get_memory_pressure() -> str:
    """Read macOS memory pressure level."""
    try:
        out = subprocess.check_output(
            ["memory_pressure"], text=True, stderr=subprocess.DEVNULL
        )
        for line in out.splitlines():
            if "System-wide memory free percentage" in line:
                pct = line.split(":")[-1].strip()
                free = int(pct.replace("%", ""))
                if free < 20:
                    return f"🔴 CRITICAL  (only {free}% free)"
                elif free < 40:
                    return f"🟡 MODERATE  ({free}% free)"
                else:
                    return f"🟢 OK        ({free}% free)"
    except Exception:
        pass
    return "Unknown"


def get_swap_usage() -> str:
    """Read swap usage via sysctl."""
    try:
        out = subprocess.check_output(
            ["sysctl", "vm.swapusage"], text=True
        )
        return out.strip().split("vm.swapusage:")[-1].strip()
    except Exception:
        return "Unknown"


def purge_inactive_memory():
    """Run `sudo purge` to free inactive RAM (requires sudo)."""
    print("\n⚡ Running memory purge (may ask for sudo password)...")
    result = subprocess.run(["sudo", "purge"])
    if result.returncode == 0:
        print("✅ Purge complete.")
    else:
        print("❌ Purge failed — try running: sudo purge")


def kill_process(pid: int, name: str):
    """Send SIGTERM to a process."""
    try:
        subprocess.run(["kill", str(pid)], check=True)
        print(f"  ✅ Killed {name} (PID {pid})")
    except subprocess.CalledProcessError:
        print(f"  ❌ Could not kill {name} (PID {pid}) — try with sudo")


# ── Report ────────────────────────────────────────────────────────────────────

def print_report(procs: List[Process], clean: bool = False):
    total_mem = sum(p.mem_mb for p in procs)

    print("\n" + "═" * 60)
    print("  🖥  MAC MEMORY MANAGER")
    print("═" * 60)
    print(f"  Memory Pressure : {get_memory_pressure()}")
    print(f"  Swap Usage      : {get_swap_usage()}")
    print(f"  Total RSS (user): {total_mem:.0f} MB")
    print("═" * 60)

    # ── Top memory consumers ──────────────────────────────────────────────────
    print("\n📊 TOP MEMORY CONSUMERS\n")
    top = sorted(procs, key=lambda p: p.mem_mb, reverse=True)[:15]
    print(f"  {'PROCESS':<40} {'MEM (MB)':>9}  {'CPU%':>6}  STATUS")
    print("  " + "─" * 62)
    for p in top:
        if p.mem_mb >= CRITICAL_THRESHOLD_MB:
            status = "🔴 CRITICAL"
        elif p.mem_mb >= WARN_THRESHOLD_MB:
            status = "🟡 HIGH"
        else:
            status = "🟢 OK"
        print(f"  {p.name:<40} {p.mem_mb:>9.1f}  {p.cpu:>6.1f}%  {status}")

    # ── Chrome breakdown ──────────────────────────────────────────────────────
    chrome_procs = [p for p in procs if "Chrome" in p.name]
    if chrome_procs:
        chrome_total = sum(p.mem_mb for p in chrome_procs)
        renderer_count = sum(1 for p in chrome_procs if "Renderer" in p.name)
        print(f"\n🌐 CHROME BREAKDOWN")
        print(f"   Total RAM used  : {chrome_total:.0f} MB")
        print(f"   Renderer tabs   : {renderer_count}  (each = ~1 open tab/extension)")
        print(f"   Recommendation  : {'⚠️  Close some tabs or enable Memory Saver' if renderer_count > 5 else '✅ Reasonable'}")

    # ── Android Studio breakdown ──────────────────────────────────────────────
    studio_procs = [p for p in procs if "Android Studio" in p.name or "studio" in p.name.lower()]
    emulator_procs = [p for p in procs if "qemu" in p.name.lower() or "emulator" in p.name.lower()]
    if studio_procs or emulator_procs:
        studio_total = sum(p.mem_mb for p in studio_procs + emulator_procs)
        print(f"\n🤖 ANDROID STUDIO")
        print(f"   Total RAM used  : {studio_total:.0f} MB")
        if emulator_procs:
            emu_mem = sum(p.mem_mb for p in emulator_procs)
            print(f"   Emulator RAM    : {emu_mem:.0f} MB  ⚠️  Kill if not actively testing")
        print(f"   Tip: Studio → Help → Change Memory Settings → cap at 2048 MB")

    # ── Safe-to-kill candidates ───────────────────────────────────────────────
    candidates = [p for p in procs if any(s in p.name for s in SAFE_TO_KILL)]
    if candidates:
        candidates_mem = sum(p.mem_mb for p in candidates)
        print(f"\n🧹 BACKGROUND PROCESSES YOU CAN SAFELY KILL")
        print(f"   Potential savings: ~{candidates_mem:.0f} MB\n")
        for p in sorted(candidates, key=lambda x: x.mem_mb, reverse=True):
            print(f"   PID {p.pid:<6}  {p.name:<35} {p.mem_mb:.1f} MB")
            if clean:
                kill_process(p.pid, p.name)

    # ── Recommendations ───────────────────────────────────────────────────────
    print(f"\n💡 QUICK ACTIONS")
    print(f"   sudo purge                  → Free inactive RAM immediately")
    print(f"   chrome://settings/performance → Enable Memory Saver in Chrome")
    print(f"   python3 {sys.argv[0]} --clean  → Auto-kill safe background processes")
    print(f"   python3 {sys.argv[0]} --watch  → Live monitor mode")
    print()


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mac Memory Manager")
    parser.add_argument("--watch", action="store_true", help="Refresh every 10s")
    parser.add_argument("--clean", action="store_true", help="Kill safe background processes")
    parser.add_argument("--purge", action="store_true", help="Run sudo purge after report")
    args = parser.parse_args()

    if args.watch:
        try:
            while True:
                subprocess.run(["clear"])
                procs = get_processes()
                print_report(procs, clean=False)
                print(f"  ⏱  Refreshing every {REFRESH_INTERVAL}s — Ctrl+C to stop")
                time.sleep(REFRESH_INTERVAL)
        except KeyboardInterrupt:
            print("\nStopped.")
    else:
        procs = get_processes()
        print_report(procs, clean=args.clean)
        if args.purge:
            purge_inactive_memory()


if __name__ == "__main__":
    main()
