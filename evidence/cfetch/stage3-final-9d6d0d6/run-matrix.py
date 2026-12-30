import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
work = root / "var" / "stage3-final-9d6d0d6"
packages = work / "matched-packages"
run_root = root / "var" / "librashader-test-runs"
manifest = json.loads((root / "var" / "stage3-system-verified" / "comparison-manifest.json").read_text(encoding="utf-8"))
env = os.environ.copy()
env["PATH"] = r"C:\msys64\clang64\bin;C:\msys64\mingw64\bin;" + env.get("PATH", "")
results = []
failures = []

for index, job in enumerate(manifest, 1):
    candidate = job["candidate"].replace("/pce-rf-send.slangp", "/pce.slangp").replace(
        "/pceav-send.slangp", "/pceav.slangp")
    reference = job["reference"]
    before = {path.name for path in run_root.glob("run-*") if path.is_dir()}
    command = [
        sys.executable, "-u", str(root / "tests" / "harness" / "compile-retroarch.py"),
        "--backend", "librashader", "--portable-config", str(packages / "config.json"),
        "--system", job["system"], "--preset", candidate,
        "--compare-preset", reference, "--driver", "d3d12", "--driver", "vulkan",
    ]
    log_path = work / f"pair-{index:02}.log"
    print(f"{index:02}/{len(manifest)} {candidate}", flush=True)
    with log_path.open("w", encoding="utf-8") as log:
        completed = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
    new_runs = sorted(path for path in run_root.glob("run-*") if path.is_dir() and path.name not in before)
    run_id = new_runs[-1].name if len(new_runs) == 1 else None
    drivers = {}
    if run_id:
        measurements = {"d3d12": [], "vulkan": []}
        for sidecar in (run_root / run_id).glob("*-comparison.json"):
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            driver = "d3d12" if "-d3d12-" in sidecar.name else "vulkan" if "-vulkan-" in sidecar.name else None
            if driver:
                measurements[driver].append(float(data["delta_e_2000"]))
        drivers = {
            driver: {"count": len(values), "max": max(values) if values else None}
            for driver, values in measurements.items()
        }
    result = {
        "pair": index, "system": job["system"], "candidate": candidate,
        "reference": reference, "run": run_id, "returncode": completed.returncode,
        "drivers": drivers,
    }
    results.append(result)
    if completed.returncode or not run_id or any(not values["count"] for values in drivers.values()):
        failures.append(index)
        print(f"  FAILED rc={completed.returncode} run={run_id} drivers={drivers}", flush=True)
    else:
        print(f"  {run_id}: d3d12={drivers['d3d12']['count']}/{drivers['d3d12']['max']:.6f} "
              f"vulkan={drivers['vulkan']['count']}/{drivers['vulkan']['max']:.6f}", flush=True)
    (work / "comparison-results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

summary = {
    "candidate_package_sha256": "6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703",
    "legacy_package_sha256": "de7f2b87a8e7a50a8cab9ee1c6730dd8f0cc686e6b761ef904057a01ec4a3f97",
    "pairs": len(results), "failures": failures,
    "d3d12_cases": sum(item.get("drivers", {}).get("d3d12", {}).get("count", 0) for item in results),
    "vulkan_cases": sum(item.get("drivers", {}).get("vulkan", {}).get("count", 0) for item in results),
    "d3d12_max": max((item["drivers"]["d3d12"]["max"] for item in results if item.get("drivers", {}).get("d3d12", {}).get("max") is not None), default=None),
    "vulkan_max": max((item["drivers"]["vulkan"]["max"] for item in results if item.get("drivers", {}).get("vulkan", {}).get("max") is not None), default=None),
}
(work / "comparison-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2), flush=True)
sys.exit(bool(failures) or len(results) != len(manifest))