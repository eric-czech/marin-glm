"""Inspect transcript input annotations in four small public UTR-variant files.

Only counts and hashes are retained. Source sequences stay in memory.
"""
import collections
import hashlib
import io
import json
from pathlib import Path
import urllib.request

import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]


def main():
    facts=json.loads((ROOT/'data/support/research/catalog/existing-benchmark-inspections.json').read_text())['residual']['mrna']
    records=[]
    for f in facts:
        if f['repo'] not in {'morrislab/utr-variants-bohn','morrislab/vep-traitgym-mrna'}:continue
        url=f'https://huggingface.co/datasets/{f["repo"]}/resolve/{f["revision"]}/{f["file"]}'
        with urllib.request.urlopen(url,timeout=60) as response:raw=response.read(16_000_001)
        assert len(raw)<=16_000_000,'Inspection exceeds small-file bound'
        assert hashlib.sha256(raw).hexdigest()==f['sha256'],'Pinned release changed'
        rows=pq.read_table(io.BytesIO(raw),columns=['sequence','cds','splice','transcript_id']).to_pylist()
        stats=collections.Counter()
        for r in rows:
            seq,cds,splice=r['sequence'],r['cds'],r['splice']
            stats['rows']+=1
            stats['cds_length_matches']+=len(cds)==len(seq)
            stats['splice_length_matches']+=len(splice)==len(seq)
            stats['has_cds_annotation']+=any(cds)
            stats['has_splice_annotation']+=any(splice)
            stats['has_transcript_id']+=bool(r['transcript_id'])
        record={k:f[k] for k in ['repo','revision','file','sha256','dataset_names']}
        record.update(bytes_read=len(raw),**stats)
        records.append(record)
        print(f['file'],dict(stats),flush=True)
    assert len(records)==4
    output=dict(inspected='2026-11-29',method='Complete pinned Parquet reads; input track lengths and nonzero annotations counted; no sequence or per-row payload retained.',files=records)
    (ROOT/'data/support/research/catalog/rna-column-inspections.json').write_text(json.dumps(output,indent=2)+'\n')


if __name__=='__main__':main()
