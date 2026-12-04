"""Inspect the selected RNA structural releases without loading tensor objects.

Usage: python scripts/inspect_rna_structure.py REVIEW_DIRECTORY
The directory contains the three official BEACON CSVs, AIDO's processed_df.csv
and das_split.pt, and the source metadata collected during the review. Large
coordinate archives and model checkpoints are deliberately unnecessary.
"""
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
import pickle
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DATE = '2026-12-01'
BEACON_IDS = dict(train='1vUaLgZifmzWzu3oshvIOOqnJGoarLvMP',
                  val='1wB1BHDk4No_Fr3Qaf9JToy3rYePMpULP',
                  test='19ZENmgtgaEHIAV0UtHaClQ5YvjpS4vIx')


class ContainersOnly(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError('Only built-in list/tuple/integer metadata is allowed')


def inspect(directory):
    p = Path(directory)
    receipt = dict(reviewed=DATE, scope='Complete selected CSVs and integer split manifest; no model inference, tensor archive, alignment search or pretraining-contamination test.',
                   files=[], beacon={}, aido={}, code=[])

    def file(name, url, revision=None, scope='Complete file'):
        b = (p/name).read_bytes()
        r = dict(file=name, url=url, revision=revision, bytes=len(b),
                 sha256=hashlib.sha256(b).hexdigest(), scope=scope)
        receipt['files'].append(r)
        return r

    rows = {}
    for split, drive_id in BEACON_IDS.items():
        name = 'beacon-'+split+'.csv'
        f = file(name, 'https://drive.google.com/file/d/'+drive_id+'/view')
        rows[split] = list(csv.DictReader((p/name).open()))
        scored = no_missing = all_missing = 0
        missing_counts = []
        for r in rows[split]:
            observed = list(map(float, r['struct'].split()))
            target = list(map(float, r['struct_true'].split()))
            assert len(r['sequence']) == len(observed) == len(target) == 100
            assert all(v >= 0 for v in target)
            assert all(x == y for x, y in zip(observed, target) if x != -1)
            n = sum(v == -1 for v in observed)
            scored += n
            no_missing += n == 0
            all_missing += n == 100
            missing_counts.append(n)
        f.update(rows=len(rows[split]), columns=['sequence', 'struct', 'struct_true'])
        receipt['beacon'][split] = dict(rows=len(rows[split]), unique_sequences=len({r['sequence'] for r in rows[split]}),
            sequence_length=100, scored_missing_positions=scored,
            fragments_with_missing_positions=len(rows[split])-no_missing,
            fragments_without_missing_positions=no_missing, fragments_with_all_positions_missing=all_missing,
            missing_positions_min=min(missing_counts), missing_positions_max=max(missing_counts),
            all_sequence_and_track_lengths_match=True, all_missing_targets_nonnegative=True,
            all_observed_values_equal_target=True)
    comparisons = []
    for left, right in [('train','val'), ('train','test'), ('val','test')]:
        a = collections.defaultdict(list)
        b = collections.defaultdict(list)
        for i, r in enumerate(rows[left]): a[r['sequence']].append(i)
        for i, r in enumerate(rows[right]): b[r['sequence']].append(i)
        shared = sorted(set(a)&set(b))
        comparisons.append(dict(left=left, right=right, shared_distinct_sequences=len(shared),
            left_affected=sum(len(a[s]) for s in shared), right_affected=sum(len(b[s]) for s in shared),
            examples=[dict(sequence_sha256=hashlib.sha256(s.encode()).hexdigest(), sequence_length=len(s),
                           left_file_row=a[s][0], right_file_row=b[s][0],
                           left_csv_line=a[s][0]+2, right_csv_line=b[s][0]+2) for s in shared[:3]]))
    receipt['beacon']['comparisons'] = comparisons

    rev = json.loads((p/'aido-data-api.json').read_text())['sha']
    base = 'https://huggingface.co/datasets/genbio-ai/rna-inverse-folding/blob/'+rev+'/'
    manifest = file('aido-das_split.pt', base+'das_split.pt', rev)
    metadata = file('aido-processed_df.csv', base+'processed_df.csv', rev)
    with zipfile.ZipFile(p/'aido-das_split.pt') as z:
        b = z.read(next(n for n in z.namelist() if n.endswith('data.pkl')))
    partitions = ContainersOnly(io.BytesIO(b)).load()
    assert isinstance(partitions, tuple) and len(partitions) == 3
    assert all(isinstance(v, int) for group in partitions for v in group)
    metadata_rows = list(csv.DictReader((p/'aido-processed_df.csv').open()))
    metadata.update(rows=len(metadata_rows), columns=list(metadata_rows[0]))
    names = ['train', 'validation', 'test']
    manifest['partition_sizes'] = dict(zip(names, map(len, partitions)))
    assert set(v for group in partitions for v in group) == set(range(len(metadata_rows)))
    seqs = {}; clusters = {}
    for name, indices in zip(names, partitions):
        group = [metadata_rows[i] for i in indices]
        seqs[name] = {r['sequence'] for r in group}
        clusters[name] = {r['cluster_seqid0.8'] for r in group}
        receipt['aido'][name] = dict(rows=len(group), unique_sequences=len(seqs[name]),
            min_length=min(int(r['length']) for r in group), max_length=max(int(r['length']) for r in group),
            sequence_clusters_80=len(clusters[name]),
            rows_at_most_200_nt=sum(int(r['length'])<=200 for r in group))
    receipt['aido']['comparisons'] = [dict(left=a, right=b,
        shared_manifest_indices=len(set(partitions[names.index(a)])&set(partitions[names.index(b)])),
        shared_distinct_sequences=len(seqs[a]&seqs[b]),
        shared_sequence_cluster_ids_80=len(clusters[a]&clusters[b]))
        for a,b in [('train','validation'),('train','test'),('validation','test')]]
    receipt['aido']['taxonomy'] = 'The inspected table supplies PDB IDs, Rfam/equivalence/cluster annotations and sequences, but no organism identifiers. No chain-level PDB-to-organism expansion is claimed.'
    archive = next(r for r in json.loads((p/'aido-data-tree.json').read_text()) if r['path']=='processed.pt.zip')
    receipt['aido']['unread_coordinate_archive'] = dict(url=base+'processed.pt.zip', bytes=archive['size'],
        sha256=archive['lfs']['oid'], scope='Repository metadata only; archive not downloaded or inspected')
    for local, repo, tree, remote in [
        ('beacon-imputation.py','terry-r123/RNABenchmark','beacon-tree.json','downstream/train_structural_score_imputation.py'),
        ('beacon-model.py','terry-r123/RNABenchmark','beacon-tree.json','model/rnalm/modeling_rnalm.py'),
        ('aido-inverse-doc.md','genbio-ai/ModelGenerator','modelgen-tree.json','docs/docs/tutorials/rna_inverse_folding.md'),
        ('aido-rif-task.py','genbio-ai/ModelGenerator','modelgen-tree.json','modelgenerator/rna_inv_fold/rif_task.py'),
        ('aido-rif-dataset.py','genbio-ai/ModelGenerator','modelgen-tree.json','modelgenerator/rna_inv_fold/data_inverse_folding/dataset.py'),
    ]:
        revision=json.loads((p/tree).read_text())['sha']
        receipt['code'].append(dict(file=remote, revision=revision,
            url=f'https://github.com/{repo}/blob/{revision}/{remote}',
            sha256=hashlib.sha256((p/local).read_bytes()).hexdigest()))
    return receipt


if __name__ == '__main__':
    result=inspect(sys.argv[1])
    (ROOT/'data/support/research/catalog/rna-structure-inspections.json').write_text(json.dumps(result, indent=2)+'\n')
    print('Inspected BEACON CSVs and AIDO sequence/split metadata; no tensor archive downloaded.')
