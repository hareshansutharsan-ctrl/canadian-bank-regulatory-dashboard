from pathlib import Path
from datetime import datetime
import requests

BASE = "https://www.bankofcanada.ca/valet"

def get_json(url: str) -> dict:
    r = requests.get(url, timeout=45)
    r.raise_for_status()
    return r.json()

def download(url: str, out_path: Path) -> None:
    r = requests.get(url, timeout=45)
    r.raise_for_status()
    out_path.write_bytes(r.content)

def main():
    out_dir = Path("data/raw/boc")
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ✅ Correct way to list all groups
    groups_index = get_json(f"{BASE}/lists/groups/json")

    # Response includes a "groups" object keyed by group code
    all_group_codes = list(groups_index.get("groups", {}).keys())

    # Only the bank financial stability indicator groups
    bank_groups = sorted([g for g in all_group_codes if g.startswith("FVI_BANKS_")])

    if not bank_groups:
        raise RuntimeError("No groups found starting with FVI_BANKS_. The API naming may have changed.")

    print(f"Found {len(bank_groups)} groups:")
    for g in bank_groups:
        print(f" - {g}")

    for g in bank_groups:
        csv_url = f"{BASE}/observations/group/{g}/csv"
        json_url = f"{BASE}/observations/group/{g}/json"

        csv_path = out_dir / f"{g}_{ts}.csv"
        json_path = out_dir / f"{g}_{ts}.json"

        try:
            download(csv_url, csv_path)
            download(json_url, json_path)
            print(f"✅ Downloaded {g}")
        except requests.HTTPError as e:
            print(f"⚠️ Skipped {g} (HTTP error): {e}")

if __name__ == "__main__":
    main()
