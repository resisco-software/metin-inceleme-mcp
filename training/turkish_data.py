"""Independent Turkish training, validation and transfer corpora with pinned contents."""

import csv
import hashlib
import json

import requests

from data import Sample, digest, fetch, older_abstracts
from metin_inceleme_mcp.metin import WORD


SYNTHETIC_URL = "https://huggingface.co/datasets/cturan/turkish-synthetic-corpus/resolve/fa602a833012ba9390f573ab44828aade1a7609e/tr_corpus.jsonl"
# Nonoverlapping byte ranges in MiB. The first four diagnostic ranges are kept outside every fit.
RANGES = {
    "diagnostic": [(0, 1, "94314a9d6daabc8d1288830d12c6873eab73eebceb0965200541105dae3e8d7d"),
                   (2048, 1, "ff503a9adf9d20f698c73a6196aa3d22f5463fcab772f6a83915bb7e00a10d61"),
                   (4096, 1, "6886b44e35710aee4eddbb1b536d49c9b283758f0f8b461c4605cfc724e81021"),
                   (7168, 1, "b968478c00d03d8c5ad46c302c50931476ff3f5f995a59b11cec14cd19307964")],
    "train": [(512, 2, "60496ae14ab9c47c2abbebefa70729e6fcf39832c0d56bbea45e678fad7f91e2"),
              (2560, 2, "a4826e1462abaf8206a5dd49cb00cb5c9106a827130d9ee40423ef3f9b611aea"),
              (4608, 2, "c9b00b585131feae7470c6acf477701f1042f2c64286dbf8e8dcc10974f78124"),
              (6656, 2, "f99bc9d8414e1bdfba3308b38638b7efacc1ec8e8542dc9b544c799a02332f69")],
    "val": [(1280, 1, "d3e9b92915e6c446a461d0e4fbf9c2b4f6e8e2aadd6d8fe40ac9c538f51ab0d5"),
            (5760, 1, "17835072a5a531394a0ece0378669c658ed26b57c96a56d7a764dc25bab27809")],
    "test": [(3328, 1, "7706b0e159e7bb4200c7a3819d414f34ebdaee44159babacfbfbe007659f131c"),
             (8064, 1, "c1d3bc77f53016fb4dbe666c41c7dd3387d21f60aa6f02b9a617d0cf3f139b7f")],
}


def synthetic(root, split, download=False):
    for i, (mb, size, expected) in enumerate(RANGES[split]):
        filename = f"tr-ood-{i}.jsonl.part" if split == "diagnostic" else f"tr-diverse-{mb}.part"
        path = root / filename
        if not path.exists() and download:
            start, length = mb * 1048576, size * 1048576
            extent = f"{start}-{start+length-1}"
            with requests.get(SYNTHETIC_URL, params={"part": mb}, headers={"Range": "bytes=" + extent},
                              stream=True, timeout=(15, 60)) as response:
                response.raise_for_status()
                if response.status_code != 206 or not response.headers.get("Content-Range", "").startswith(f"bytes {extent}/"):
                    raise ValueError("Server did not return the specified range")
                data = response.raw.read(length + 1)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Unexpected content: {filename}")
            path.write_bytes(data)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch: {filename}")
        source = f"synthetic_tr_{i}" if split == "diagnostic" else "synthetic_tr"
        for line in data.splitlines()[1:-1]:
            row = json.loads(line)
            yield Sample("synthetic:" + row["id"], source, 1, row["text"])


def extra_training(root, download=False):
    # These short originals were ineligible for both previous 300-word evaluations.
    originals = [r for r in older_abstracts(root, "tr", "dev") if len(WORD.findall(r.text)) < 275]
    return originals + list(synthetic(root, "train", download))


def independent_sources(root, download=False):
    path = root / "bilkent-v1.csv"
    url = "https://raw.githubusercontent.com/selimfirat/bilkent-turkish-writings-dataset/e84d5ba72c5a52878f18b786153480bb9df99ba2/versions/v1/texts.csv"
    fetch(path, url, "27d1168ce0cecd57e351fd8a8ff46b9348ce19f8b5b32c36a5f3f92dc24870fd", download)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            body = row["text"]
            yield Sample("bilkent:" + digest(body), "bilkent_essays", 0, body)
    for offset, checksum in [(64, "cdfac5a0e4a6d3b4a4aabe29cb83a0cccd60304332cedc2f88743af1295031ac"),
                             (1024, "31d74009602852089d8722495aff598a9ea4924151226d76ae073925c8dfc824")]:
        path = root / f"bilge-stories-{offset}.jsonl"
        if not path.exists() and download:
            params = {"dataset": "BILGEM-AI/BILGE-Synthetic-Stories", "config": "default", "split": "train",
                      "revision": "ab6ba3710a5064b470a43a23f1d1d5705d11a3ab", "offset": offset, "length": 64}
            response = requests.get("https://datasets-server.huggingface.co/rows", params=params, timeout=60)
            response.raise_for_status()
            lines = [json.dumps(r["row"]["text"], ensure_ascii=False) for r in response.json()["rows"]
                     if not r.get("truncated_cells")]
            raw = ("\n".join(lines) + "\n").encode("utf-8")
            if hashlib.sha256(raw).hexdigest() != checksum:
                raise ValueError("Unexpected story corpus revision")
            path.write_bytes(raw)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch: {path.name}")
        for line in raw.splitlines():
            body = json.loads(line)
            yield Sample("bilge:" + digest(body), "bilge_stories", 1, body)
