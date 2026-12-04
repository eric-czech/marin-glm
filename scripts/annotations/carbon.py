"""Find matching Carbon-A discrete CDS releases. Never fetch probabilities or genomes."""

import json, re, subprocess
from concurrent.futures import ThreadPoolExecutor
from intervals import CACHE, ROOT

API = "https://huggingface.co/api/buckets/HuggingFaceBio/genbank-annotations/tree/"
BASE = "https://huggingface.co/buckets/HuggingFaceBio/genbank-annotations/resolve/"


def dirs(prefix):
    headers = CACHE / (prefix.replace("/", "-") + ".headers")
    url = API + prefix + "?recursive=false&limit=1000"
    while url:
        records = json.loads(
            subprocess.check_output(["curl", "-LfsS", "--retry", "3", "-D", str(headers), url])
        )
        for r in records:
            if r["type"] == "directory":
                yield r["path"]
        match = re.search(r'link: <([^>]+)>; rel="next"', headers.read_text(), re.I)
        url = match[1] if match else None


def prepare():
    species = json.loads((ROOT / "data/support/cache/annotation-atlas.json").read_text())["species"]
    lookup = {s["carbon"]: (n, s) for n, s in species.items() if s.get("carbon")}
    folders = list(dirs("cds"))

    def fetch(prefix):
        return [p for p in dirs(prefix) if p.split("/")[-1] in lookup]

    jobs = []
    with ThreadPoolExecutor(3) as pool:
        for result in pool.map(fetch, folders):
            for path in result:
                acc = path.split("/")[-1]
                name, s = lookup[acc]
                jobs.append(
                    dict(
                        tax=s["tax"],
                        assembly=acc,
                        name=name,
                        url=BASE + path + "/annotations.gff3.gz",
                        format="carbon",
                        producer="HuggingFaceBio",
                        label="Carbon-A · " + acc + " · discrete CDS calls",
                    )
                )
    (CACHE / "carbon.json").write_text(json.dumps(jobs))
    print("Found", len(jobs), "of", len(lookup), flush=True)


if __name__ == "__main__":
    prepare()
