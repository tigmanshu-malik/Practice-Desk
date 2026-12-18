"""Upload the demo fixtures into the seeded workspaces through the public API (no shortcuts).

Usage: python scripts/load_demo.py --base http://127.0.0.1:8000 --email owner@northbridge.demo --password ...
"""
import argparse
import sys
from pathlib import Path

import httpx

FOLDERS = {
    "01_Juniper_Transit": "Juniper Transit",
    "02_Meridian_Venue_Works": "Meridian Venue Works",
    "03_Cedar_Fulfilment": "Cedar Fulfilment",
    "04_OCR_And_Recovery": "OCR and Recovery",
}
MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--fixtures", default=str(Path(__file__).resolve().parents[1] / "fixtures" / "UBI_SDE_Dense_Demo_Fixtures"))
    args = parser.parse_args()
    client = httpx.Client(base_url=args.base.rstrip("/") + "/api/v1", timeout=120)
    token = client.post("/auth/login", json={"email": args.email, "password": args.password})
    token.raise_for_status()
    client.headers["Authorization"] = "Bearer " + token.json()["access_token"]
    firms = client.get("/firms").json()
    spaces = {w["name"]: w for f in firms for w in client.get(f"/firms/{f['id']}/workspaces").json()}
    for folder, name in FOLDERS.items():
        if name not in spaces:
            print(f"skip {folder}: no workspace named {name!r}", file=sys.stderr)
            continue
        files = sorted(p for p in (Path(args.fixtures) / folder).iterdir() if p.suffix.lower() in MIME)
        parts = [("files", (p.name, p.read_bytes(), MIME[p.suffix.lower()])) for p in files]
        res = client.post(f"/workspaces/{spaces[name]['id']}/documents", files=parts)
        if res.status_code != 202:
            # A batch is atomic, so a rejected file (e.g. the damaged PDF) rejects the batch: retry one by one.
            for part in parts:
                single = client.post(f"/workspaces/{spaces[name]['id']}/documents", files=[part])
                print(f"  {part[1][0]}: {single.status_code} {single.json().get('detail', '') if single.status_code != 202 else 'accepted'}")
        else:
            for path, item in zip(files, res.json()["items"]):
                print(f"  {path.name} -> {item['status']}{' (duplicate)' if item.get('duplicate') else ''}")
        print(f"{name}: submitted {len(files)} file(s)")


if __name__ == "__main__":
    main()
