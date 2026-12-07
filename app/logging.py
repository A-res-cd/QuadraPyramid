from pathlib import Path

LOG_FILE = Path(__file__).resolve().parents[1] / "debug.log"

def print_logging(asset_groups, load_seconds):
    with LOG_FILE.open("w", encoding='utf-8') as log:
        log.write(f"Assets loaded in {load_seconds:.3f} seconds\n")
        for label, assets in asset_groups.items():
            names = ", ".join(str(name) for name in assets) or "(none)"
            log.write(f"{label} ({len(assets)}): {names}\n")
