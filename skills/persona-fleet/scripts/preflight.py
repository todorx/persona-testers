#!/usr/bin/env python3
"""Capacity check to run BEFORE booting any simulator or emulator.

Read-only: it never starts, installs or downloads anything. It answers one
question: how many phones can this machine run at the same time right now
without freezing or crashing?

    python3 preflight.py            # JSON on stdout
    python3 preflight.py --human    # one short paragraph for the user

Standard library only. macOS and Linux. (Windows is not supported.)
"""
import argparse
import functools
import glob
import json
import os
import re
import shutil
import subprocess
import sys

GB = 1024 ** 3


def run(cmd, env=None, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


# --------------------------------------------------------------------- memory


def memory():
    """Return dict: total, available, swap_used, swap_total (bytes), pressure."""
    out = {"total": 0, "available": 0, "swap_used": 0, "swap_total": 0, "pressure": None}
    if sys.platform == "darwin":
        out["total"] = int(run(["sysctl", "-n", "hw.memsize"]).strip() or 0)
        vm = run(["vm_stat"])
        m = re.search(r"page size of (\d+) bytes", vm)
        page = int(m.group(1)) if m else 16384

        def pages(label):
            mm = re.search(r"%s:\s+(\d+)\." % label, vm)
            return int(mm.group(1)) if mm else 0

        # free + inactive + speculative is what macOS can hand out without paging
        out["available"] = (pages("Pages free") + pages("Pages inactive") + pages("Pages speculative")) * page
        sw = run(["sysctl", "-n", "vm.swapusage"])

        def swap_val(label):
            mm = re.search(r"%s = ([\d.]+)([MG])" % label, sw)
            if not mm:
                return 0
            v = float(mm.group(1))
            return int(v * (GB if mm.group(2) == "G" else 1024 ** 2))

        out["swap_total"], out["swap_used"] = swap_val("total"), swap_val("used")
        lvl = run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]).strip()
        out["pressure"] = {"1": "normal", "2": "warning", "4": "critical"}.get(lvl)
    else:
        try:
            info = {}
            for line in open("/proc/meminfo"):
                k, v = line.split(":", 1)
                info[k] = int(v.strip().split()[0]) * 1024
            out["total"] = info.get("MemTotal", 0)
            out["available"] = info.get("MemAvailable", 0)
            out["swap_total"] = info.get("SwapTotal", 0)
            out["swap_used"] = out["swap_total"] - info.get("SwapFree", 0)
            out["pressure"] = "normal"
        except Exception:
            pass
    return out


def top_memory_apps(n=3):
    """Biggest memory users, grouped by app, so we can suggest what to close."""
    groups = {}
    if sys.platform == "darwin":
        for line in run(["ps", "-axo", "rss=,command="]).splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) != 2 or not parts[0].isdigit():
                continue
            rss, cmd = int(parts[0]) * 1024, parts[1]
            if "CoreSimulator" in cmd:
                name = "iOS Simulator"
            else:
                m = re.match(r"^(.*?\.app)/Contents/", cmd)
                if not m:
                    continue
                name = os.path.basename(m.group(1))[:-4]
            groups[name] = groups.get(name, 0) + rss
    else:
        for line in run(["ps", "-eo", "rss=,comm="]).splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and parts[0].isdigit():
                groups[parts[1]] = groups.get(parts[1], 0) + int(parts[0]) * 1024
    top = sorted(groups.items(), key=lambda kv: -kv[1])[:n]
    return [{"app": k, "gb": round(v / GB, 1)} for k, v in top]


# ------------------------------------------------------------------- android


@functools.lru_cache(maxsize=1)
def sdk_roots():
    roots = []
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(var):
            roots.append(os.environ[var])
    roots.append(os.path.expanduser("~/Library/Android/sdk"))
    roots.append(os.path.expanduser("~/Android/Sdk"))
    # Homebrew installs (Apple Silicon and Intel) and the Flutter-configured SDK
    for r in ("/opt/homebrew/share/android-commandlinetools", "/usr/local/share/android-commandlinetools",
              "/opt/homebrew/share/android-sdk", "/usr/local/share/android-sdk"):
        roots.append(r)
    flutter = shutil.which("flutter")
    if flutter:
        cfg = run([flutter, "config", "--list"], timeout=20)
        m = re.search(r"android-sdk:\s*(\S.*)", cfg)
        if m:
            roots.append(m.group(1).strip())
    adb = shutil.which("adb")
    if adb:
        roots.append(os.path.dirname(os.path.dirname(os.path.realpath(adb))))
    seen, out = set(), []
    for r in roots:
        if r and os.path.isdir(r) and r not in seen:
            seen.add(r)
            out.append(r)
    return tuple(out)


def find_tool(name, subdirs):
    p = shutil.which(name)
    if p:
        return p
    for root in sdk_roots():
        for sub in subdirs:
            cand = os.path.join(root, sub, name)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
    return None


def avd_home():
    if os.environ.get("ANDROID_AVD_HOME"):
        return os.environ["ANDROID_AVD_HOME"]
    base = os.environ.get("ANDROID_USER_HOME") or os.path.expanduser("~/.android")
    return os.path.join(base, "avd")


def android_info():
    adb = find_tool("adb", ["platform-tools"])
    emu = find_tool("emulator", ["emulator"])
    avds = []
    if emu:
        env = dict(os.environ, ANDROID_AVD_HOME=avd_home())
        avds = [a.strip() for a in run([emu, "-list-avds"], env=env).splitlines() if a.strip() and " " not in a.strip()]
    if not avds and os.path.isdir(avd_home()):
        avds = sorted(f[:-4] for f in os.listdir(avd_home()) if f.endswith(".ini"))
    images = []
    for root in sdk_roots():
        for d in glob.glob(os.path.join(root, "system-images", "*", "*")):
            if os.path.isdir(d):
                images.append("/".join(d.split(os.sep)[-2:]))
    return {"adb": adb, "emulator": emu, "avds": avds, "system_images": sorted(set(images)), "avd_home": avd_home()}


def running_android():
    """Count running emulators and their real memory use."""
    rss, n = 0, 0
    for line in run(["ps", "-axo", "rss=,command="]).splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[0].isdigit() and "qemu-system" in parts[1]:
            n += 1
            rss += int(parts[0]) * 1024
    return n, rss


# ----------------------------------------------------------------------- ios


def ios_info():
    if sys.platform != "darwin" or not shutil.which("xcrun"):
        return {"available": False, "devices": [], "booted": 0, "axe": None}
    devices, booted = [], 0
    raw = run(["xcrun", "simctl", "list", "devices", "available", "-j"])
    try:
        data = json.loads(raw)
        for runtime, devs in data.get("devices", {}).items():
            ver = runtime.rsplit(".", 1)[-1]
            for d in devs:
                if not re.match(r"iPhone|iPad", d.get("name", "")):
                    continue
                devices.append({"name": d["name"], "udid": d["udid"], "state": d["state"], "runtime": ver})
                if d["state"] == "Booted":
                    booted += 1
    except Exception:
        pass
    return {"available": True, "devices": devices, "booted": booted, "axe": shutil.which("axe")}


# ------------------------------------------------------------------- planning


def slots_for(cost_gb, avail_gb, reserve_gb, pressure, swap_ratio, cores, cap):
    usable = avail_gb - reserve_gb
    n = int(usable // cost_gb) if usable > 0 else 0
    n = min(n, max(1, cores // 3), cap)
    if pressure == "critical":
        n = 0
    elif pressure == "warning" or swap_ratio > 0.8:
        n = min(n, 1)
    return max(n, 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--human", action="store_true", help="print a short paragraph instead of JSON")
    ap.add_argument("--max", type=int, default=4, help="hard cap on parallel phones (default 4)")
    ap.add_argument("--reserve-gb", type=float, default=3.0, help="memory kept free for the OS and the AI session (default 3)")
    ap.add_argument("--ios-gb", type=float, default=1.0, help="estimated memory per iOS simulator (default 1.0)")
    ap.add_argument("--android-gb", type=float, default=3.0, help="estimated memory per Android emulator (default 3.0)")
    args = ap.parse_args()

    mem = memory()
    avail_gb = mem["available"] / GB
    swap_ratio = (mem["swap_used"] / mem["swap_total"]) if mem["swap_total"] else 0.0
    cores = os.cpu_count() or 1

    android = android_info()
    ios = ios_info()
    n_emu, emu_rss = running_android()
    android_gb = args.android_gb
    if n_emu:
        # trust what running emulators really use over our guess
        android_gb = max(1.5, 1.2 * emu_rss / GB / n_emu)

    s_ios = slots_for(args.ios_gb, avail_gb, args.reserve_gb, mem["pressure"], swap_ratio, cores, args.max)
    s_and = slots_for(android_gb, avail_gb, args.reserve_gb, mem["pressure"], swap_ratio, cores, args.max)
    s_mix = slots_for(max(args.ios_gb, android_gb), avail_gb, args.reserve_gb, mem["pressure"], swap_ratio, cores, args.max)

    # one phone that is tight but possible, only if the user accepts the risk
    def risky(cost):
        return int(mem["pressure"] != "critical" and avail_gb >= cost + 0.5)

    warnings = []
    if swap_ratio > 0.7:
        warnings.append("Swap is %d%% full, so the machine is already paging to disk." % round(swap_ratio * 100))
    if mem["pressure"] in ("warning", "critical"):
        warnings.append("macOS reports %s memory pressure." % mem["pressure"])
    if android["avd_home"] and os.path.isdir(android["avd_home"]):
        free = shutil.disk_usage(android["avd_home"]).free / GB
        if free < 20:
            warnings.append("Only %.0f GB of disk free where the Android emulators live." % free)
    if not android["adb"]:
        warnings.append("Android: adb not found (Android testing unavailable).")
    elif not android["avds"]:
        warnings.append("Android: no emulators (AVDs) exist yet; creating one downloads a system image.")
    if ios["available"] and not ios["axe"]:
        warnings.append("iOS: AXe is not installed (needed to tap and type; `brew install cameroncooke/axe/axe`).")
    if not ios["available"] and sys.platform == "darwin":
        warnings.append("iOS: Xcode command-line tools not found (iOS testing unavailable).")

    result = {
        "platform": sys.platform,
        "ram_gb": round(mem["total"] / GB, 1),
        "available_gb": round(avail_gb, 1),
        "swap_used_gb": round(mem["swap_used"] / GB, 1),
        "swap_total_gb": round(mem["swap_total"] / GB, 1),
        "pressure": mem["pressure"],
        "cores": cores,
        "assumed_gb_per_phone": {"ios": args.ios_gb, "android": round(android_gb, 1)},
        "reserve_gb": args.reserve_gb,
        "slots": {"ios": s_ios, "android": s_and, "mixed": s_mix},
        "slots_if_user_accepts_risk": {"ios": risky(args.ios_gb) if not s_ios else s_ios,
                                       "android": risky(android_gb) if not s_and else s_and},
        "running": {"android_emulators": n_emu, "ios_booted": ios["booted"]},
        "tools": {"adb": android["adb"], "emulator": android["emulator"], "axe": ios["axe"],
                  "xcrun": bool(ios["available"])},
        "android_avds": android["avds"],
        "android_system_images": android["system_images"],
        "android_avd_home": android["avd_home"],
        "ios_devices": ios["devices"],
        "top_memory": top_memory_apps(),
        "warnings": warnings,
    }
    result["summary"] = summarize(result)

    if args.human:
        print(result["summary"])
        for w in warnings:
            print("- " + w)
    else:
        print(json.dumps(result, indent=2))


def summarize(r):
    s = r["slots"]
    where = "%.1f GB free of %.0f GB" % (r["available_gb"], r["ram_gb"])
    if r["pressure"] == "critical":
        return "Not now: this machine is out of memory (%s). Close some apps first." % where
    if s["ios"] == 0 and s["android"] == 0:
        risk = r["slots_if_user_accepts_risk"]
        msg = "Too tight to run phones safely right now (%s)." % where
        if risk["ios"]:
            msg += " One iOS simulator is possible if you accept the risk."
        top = ", ".join("%s %.1f GB" % (t["app"], t["gb"]) for t in r["top_memory"])
        if top:
            msg += " Biggest memory users: %s. Closing some would free room." % top
        return msg
    parts = []
    if r["tools"]["xcrun"]:
        parts.append("iOS: %d at a time" % s["ios"])
    if r["tools"]["adb"]:
        parts.append("Android: %d at a time" % s["android"])
    tight = " Memory is tight, so I'll go slowly." if (r["warnings"] and any("Swap" in w or "pressure" in w for w in r["warnings"])) else ""
    return "This machine can run %s (%s).%s" % (", ".join(parts) or "no phones", where, tight)


if __name__ == "__main__":
    main()
