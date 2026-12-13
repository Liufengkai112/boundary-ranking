"""Download the annotated Exathlon trajectories and verify Git blob identities."""
import argparse, csv, hashlib, io, json, os, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REV = json.loads((ROOT / "protocol.json").read_text(encoding="utf-8"))["commit"]
BASE = "https://raw.githubusercontent.com/exathlonbenchmark/exathlon/" + REV + "/"

def request(url):
    return urlopen(Request(url, headers={"User-Agent": "Exathlon-boundary-study/1.0"}), timeout=120)

def fetch(entry, cache):
    rel, size, git_sha = entry["path"], entry["size"], entry["sha"]
    out = cache / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    def dig(path):
        h = hashlib.sha1(f"blob {size}\0".encode())
        s = hashlib.sha256()
        with path.open("rb") as f:
            while block := f.read(1024*1024):
                h.update(block)
                s.update(block)
        return h.hexdigest(), s.hexdigest()
    for attempt in range(6):
        if out.exists() and out.stat().st_size == size:
            git, sha = dig(out)
            if git == git_sha:
                return {**entry, "sha256": sha}
        try:
            tmp = out.with_suffix(out.suffix + ".part")
            with request(BASE + rel) as src, tmp.open("wb") as dst:
                while block := src.read(1024*1024):
                    dst.write(block)
            if tmp.stat().st_size != size or dig(tmp)[0] != git_sha:
                raise ValueError(f"incomplete Git blob {rel}: {tmp.stat().st_size}/{size}")
            os.replace(tmp, out)
            print("verified", rel, size, flush=True)
        except Exception:
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    git, sha = dig(out)
    assert git == git_sha
    return {**entry, "sha256": sha}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, default=ROOT/"cache")
    p.add_argument("--jobs", type=int, default=6)
    args = p.parse_args()
    cache = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    tree = json.load(request("https://api.github.com/repos/exathlonbenchmark/exathlon/git/trees/"+REV+"?recursive=1"))
    assert not tree["truncated"]
    entries = {e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
    gt = "data/raw/ground_truth.zip"
    manifest = [fetch(entries[gt], cache)]
    with zipfile.ZipFile(cache/gt) as z, z.open("data/raw/ground_truth.csv") as f:
        rows = list(csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")))
    d = ROOT/"inputs"
    d.mkdir(exist_ok=True)
    with (d/"events.csv").open("w",newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    names = sorted({r["trace_name"] for r in rows})
    selected = [entries["LICENSE"]]
    for name in names:
        base = f"data/raw/app{name.split('_')[0]}/{name}"
        paths = [x for x in entries if x == base+".zip" or x.startswith(base+"/")]
        assert paths, name
        selected.extend(entries[x] for x in sorted(paths))
    with ThreadPoolExecutor(args.jobs) as ex:
        manifest.extend(ex.map(lambda e: fetch(e, cache), selected))
    (d/"source_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")

if __name__=="__main__":
    main()

