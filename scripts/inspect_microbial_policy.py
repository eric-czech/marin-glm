"""Inspect small public benchmark releases; retain metadata, never sequence payloads."""
import collections
import concurrent.futures
import csv
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
IPRO='4266b521bc6617db939c5871cb1b6850dff63fdb'
GENER='6c682a709c8bc801e942a8c410dca165d8f4c199'
LABELS='84c24cb24c19fb795fa0be96fa68cbaf4a19e3f0'
PHENOTYPE_DNA='ab25b3a84dc5022757ff6230e5b84135af195510'
CONFIGS={
    'genosm-gene-class':'gene_classification_bacteria',
    'genosm-amr':'drug_resistence_prediction',
    **{'genosm-fitness-'+key:'fitness_prediction_'+value for key,value in [
        ('glucose','Min-media-glucose_nutrient'),('arabinose','L-Arabinose_C'),
        ('pyruvate','Pyruvate_C'),('alanine','D-Alanine_N'),('ammonium','Ammonium-chloride_N'),
        ('histidine','L-Histidine_nutrient'),('cisplatin','Cisplatin_stress'),('perchlorate','perchlorate_stress')]}}
TRAITS={'gram':'gideon_Gram positive','anaerobe':'gideon_Anaerobe','motile':'gideon_Motile',
        'spores':'gideon_Spore formation','hemolysis':'gideon_Beta hemolysis'}


def fetch(url,headers=None):
    for attempt in range(4):
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'marin-glm public release inspection',**(headers or {})})
            with urllib.request.urlopen(request,timeout=60) as r:return r.read(),dict(r.headers)
        except Exception:
            if attempt==3:raise
            time.sleep(1+attempt)


def ipro_file(item):
    index,split=item
    path=f'Benchmark Dataset/{split.title()}/{index}_{split}.txt'
    url=f'https://raw.githubusercontent.com/Jackie-Suv/iPro-MP/{IPRO}/'+urllib.parse.quote(path)
    raw,_=fetch(url);lines=raw.decode().splitlines();records=[];header=None;parts=[]
    for line in lines:
        if line.startswith('>'):
            if header:records.append((header,''.join(parts)))
            header=line[1:];parts=[]
        elif line.strip():parts.append(line.strip())
    if header:records.append((header,''.join(parts)))
    prefixes=collections.Counter(h.rsplit('--',1)[0] for h,s in records)
    groups={}
    for prefix,n in prefixes.items():
        cls='cds-negative' if prefix.endswith(' CDS') else 'convergent-negative' if prefix.endswith(' Convergent') else 'promoter'
        groups[cls]=groups.get(cls,0)+n
    assert set(groups)=={'promoter','cds-negative','convergent-negative'},(index,prefixes)
    lengths=collections.Counter(len(s) for h,s in records);assert set(lengths)=={81}
    organism=next(k for k in prefixes if not k.endswith((' CDS',' Convergent')))
    return dict(index=index,split=split,path=path,url=url,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
        rows=len(records),class_counts=groups,organism=organism,length_counts=dict(lengths),
        method='Full FASTA read; header without CDS/Convergent suffix is positive; both suffix classes are negative.')


def gener_file(item):
    task,config,split=item;path=f'{config}/{split}.parquet'
    url=f'https://huggingface.co/datasets/GenerTeam/prokaryotic-gener-tasks/resolve/{GENER}/{path}'
    if split=='test':
        raw,_=fetch(url);table=pq.read_table(io.BytesIO(raw));seq=table['sequence'].to_pylist();labels=table['label'].to_pylist()
        record=dict(task=task,config=config,split=split,path=path,url=url,bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),rows=table.num_rows,columns=table.column_names,
            schema=str(table.schema),sequence_length_min=min(map(len,seq)),sequence_length_max=max(map(len,seq)),
            missing_sequence=sum(s is None or s=='' for s in seq),missing_label=sum(v is None for v in labels),method='Full test Parquet read')
        if task in {'genosm-gene-class','genosm-amr'}:record['class_counts']=dict(collections.Counter(map(str,labels)))
        else:record['label_range']=[min(labels),max(labels)]
        return record
    # Train counts/schema need only the footer. Range responses are checked to
    # avoid mistaking an ignored Range request for a correct metadata slice.
    tail,headers=fetch(url+'?inspection=footer',{'Range':'bytes=-8'})
    assert len(tail)==8 and tail[-4:]==b'PAR1',(path,len(tail),headers)
    size=int.from_bytes(tail[:4],'little')
    chunk,headers=fetch(url+'?inspection=metadata',{'Range':f'bytes=-{size+8}'})
    assert len(chunk)==size+8,(path,len(chunk),size)
    metadata=pq.read_metadata(pa.BufferReader(b'PAR1'+chunk))
    return dict(task=task,config=config,split=split,path=path,url=url,rows=metadata.num_rows,
        columns=metadata.schema.names,metadata_bytes=len(chunk),metadata_sha256=hashlib.sha256(chunk).hexdigest(),
        schema=str(metadata.schema),method='Validated Parquet footer range read; train payload not downloaded')


def main():
    result=dict(inspected='2026-11-29',ipro_revision=IPRO,gener_revision=GENER,phenotype_labels_revision=LABELS)
    # These strain-to-species resolutions were reviewed against NCBI taxonomy;
    # refreshing source files must preserve the curated identity decisions.
    output=ROOT/'data/support/research/catalog/microbial-public-eval-inspections.json'
    result['ipro_taxonomy']=json.loads(output.read_text())['ipro_taxonomy']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        result['ipro_files']=list(pool.map(ipro_file,[(i,s) for i in range(1,24) for s in ['train','test']]))
        print('iPro-MP:',len(result['ipro_files']),'files;',sum(r['rows'] for r in result['ipro_files']),'records',flush=True)
        result['gener_files']=list(pool.map(gener_file,[(t,c,s) for t,c in CONFIGS.items() for s in ['train','test']]))
        print('GENERanno:',len(result['gener_files']),'files inspected',flush=True)
    url=f'https://huggingface.co/datasets/macwiatrak/bacbench-phenotypic-traits-protein-sequences/resolve/{LABELS}/labels.csv'
    raw,_=fetch(url);rows=list(csv.DictReader(io.StringIO(raw.decode())))
    result['phenotypes']=dict(url=url,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),rows=len(rows),traits={})
    union=set()
    for key,field in TRAITS.items():
        subset=[r for r in rows if r[field] in ['+','-']];union.update(r['genome_name'] for r in subset)
        result['phenotypes']['traits'][key]=dict(column=field,rows=len(subset),class_counts=dict(collections.Counter(r[field] for r in subset)),
            genera=len({r['genus'] for r in subset}),species=len({r['species'] for r in subset}),
            genome_ids_sha256=hashlib.sha256('\n'.join(sorted(r['genome_name'] for r in subset)).encode()).hexdigest())
    result['phenotypes']['union_genomes']=len(union)
    dna_raw,_=fetch(f'https://huggingface.co/api/datasets/macwiatrak/bacbench-phenotypic-traits-dna/revision/{PHENOTYPE_DNA}')
    dna=json.loads(dna_raw);assert dna['sha']==PHENOTYPE_DNA
    result['phenotype_dna']=dict(revision=PHENOTYPE_DNA,gated=dna['gated'],files=[r['rfilename'] for r in dna['siblings']])
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('Phenotype counts:',{k:v['class_counts'] for k,v in result['phenotypes']['traits'].items()},'union',len(union),flush=True)
    print('Retained inspection metadata:',output)


def verify_phenotype_dna():
    """Read only genome-name columns from large DNA files, with range bounds."""
    output=ROOT/'data/support/research/catalog/microbial-public-eval-inspections.json';result=json.loads(output.read_text())
    rev=result['phenotype_dna']['revision']
    tree,_=fetch(f'https://huggingface.co/api/datasets/macwiatrak/bacbench-phenotypic-traits-dna/tree/{rev}/data?limit=1000')
    files=[r for r in json.loads(tree) if r['path'].endswith('.parquet')]
    class RangeFile(io.RawIOBase):
        def __init__(self,url,size):super().__init__();self.url=url;self.size=size;self.pos=0;self.bytes=0
        def readable(self):return True
        def seekable(self):return True
        def tell(self):return self.pos
        def seek(self,offset,whence=0):
            self.pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
            return self.pos
        def read(self,n=-1):
            if n<0:n=self.size-self.pos
            n=min(n,self.size-self.pos)
            if n<=0:return b''
            assert n<1024*1024,'Unexpected bulk DNA read'
            raw,_=fetch(self.url+f'?inspection=names-{self.pos}-{n}',{'Range':f'bytes={self.pos}-{self.pos+n-1}'})
            assert len(raw)==n,(len(raw),n)
            self.pos+=n;self.bytes+=n;return raw
    def inspect_file(r):
        u=f'https://huggingface.co/datasets/macwiatrak/bacbench-phenotypic-traits-dna/resolve/{rev}/{r["path"]}'
        stream=RangeFile(u,r['size']);table=pq.ParquetFile(stream).read(columns=['genome_name'],use_threads=False)
        return set(table['genome_name'].to_pylist()),dict(path=r['path'],rows=table.num_rows,bytes_read=stream.bytes,file_bytes=r['size'])
    ids=set();scans=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for names,record in pool.map(inspect_file,files):ids.update(names);scans.append(record)
    raw,_=fetch(result['phenotypes']['url']);rows=list(csv.DictReader(io.StringIO(raw.decode())))
    for key,field in TRAITS.items():
        targets={r['genome_name'] for r in rows if r[field] in ['+','-']}
        result['phenotypes']['traits'][key]['dna_genome_matches']=len(targets&ids)
        result['phenotypes']['traits'][key]['dna_missing_genomes']=sorted(targets-ids)
    result['phenotype_dna'].update(genome_rows=sum(r['rows'] for r in scans),unique_genome_ids=len(ids),column_scans=scans,
        bytes_read=sum(r['bytes_read'] for r in scans),method='All genome_name columns read through bounded HTTP ranges; dna_sequence columns not read')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('DNA input matches:',{k:(v['dna_genome_matches'],len(v['dna_missing_genomes'])) for k,v in result['phenotypes']['traits'].items()},flush=True)


if __name__=='__main__':
    main()
    verify_phenotype_dna()
