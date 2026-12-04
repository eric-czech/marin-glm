"""Author the three organism views; preserve cited mappings and stable organism IDs.

Run as a curation operation, not as a migration during builds. Display groups
are not additional taxa. No broad source population is expanded into species.
"""
import collections
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def curate(d):
    nodes={n['id']:n for n in d['coverage_nodes']}
    populations={p['id']:p for p in d['populations']}
    oldrows={r['id']:json.loads(r['metadata_json'])|{'populations':json.loads(r['population_ids_json'])} for r in d['coverage_rows']}
    taxonomy=json.loads((ROOT/'data/support/research/catalog/taxonomy-inspections.json').read_text())
    inspection_file=ROOT/'data/support/research/catalog/organism-view-inspections.json'
    inspection=json.loads(inspection_file.read_text())
    taxonomy_evidence={}
    for record in inspection['records']:
        sid='organism-view-taxonomy-'+str(record['tax_id']);eid=sid+'-classification'
        source=dict(id=sid,title='NCBI taxonomy: '+record['name'],kind='taxonomy',url=record['source'],
            version='NCBI Datasets v2 taxonomy',retrieved=inspection['inspected'],sha256=hashlib.sha256(inspection_file.read_bytes()).hexdigest(),
            local_path='data/support/research/catalog/organism-view-inspections.json',availability='available',notes='Taxonomic identity and parent IDs inspected; no sequence inventory inferred.')
        evidence=dict(id=eid,source_id=sid,locator='Taxonomy node: organism_name, rank and lineage; retained inspection manifest',url=record['source'],basis='documentation',
            statement=f"Taxon {record['tax_id']} is {record['name']} ({record['rank']}); parent taxon IDs: {', '.join(map(str,record['parents']))}. Used for organism placement and display ancestry, not as evidence of an evaluation's organism inventory.",inspected=inspection['inspected'])
        for table,value in [('sources',source),('evidence',evidence)]:
            previous=next((x for x in d[table] if x['id']==value['id']),None)
            if previous:previous.update(value)
            else:d[table].append(value)
        taxonomy_evidence[record['tax_id']]=eid

    def node(id,parent,label,scientific,taxid,population=None,rank='Clade',note=''):
        pid=population or id
        if pid not in populations:
            p=dict(id=pid,name=scientific,rank=rank.lower(),parent_id=nodes[parent]['population_id'],ncbi_taxid=taxid,notes='Reviewed taxonomy; display groups remain separate from biological taxa.')
            d['populations'].append(p);populations[pid]=p
        elif pid==id:populations[pid].update(name=scientific,rank=rank.lower(),ncbi_taxid=taxid)
        n=dict(id=id,parent_id=parent,population_id=pid,label=label,scientific=scientific,rank=rank,note=note,section=nodes[parent]['section'],jump=None,sources_json=json.dumps(['https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(taxid)]))
        if id in nodes:nodes[id].update(n)
        else:d['coverage_nodes'].append(n);nodes[id]=n

    node('primates','mammalia','Primates','Primates',9443,rank='Order')
    node('rodentia','mammalia','Rodents','Rodentia',9989,rank='Order')
    node('humans','primates','Humans','Homo sapiens',9606,population='human',rank='Species')
    node('ciliophora','alveolata','Ciliates','Ciliophora',5878,rank='Phylum')
    node('bacillariophyta','stramenopiles','Diatoms','Bacillariophyta',2836,rank='Phylum')
    node('pandanales','monocots','Screwpine relatives','Pandanales',40550,rank='Order')
    # This is navigation, not a taxonomic supergroup.
    node('other-euk','eukaryota','Other eukaryotic lineages','',2759,population='euk',rank='',note='Navigation group; these lineages do not constitute a clade.')
    nodes['unplaced']['label']='Other records'

    def descriptor(id):
        n=nodes[id]
        return dict(id=id,label=n['label'],source=next(iter(json.loads(n['sources_json'])),None),scientific=n['scientific'],rank=n['rank'])

    # Each item is one compact biological/target row. Paths are selected display
    # boundaries, rather than a copy of the full ancestry.
    groups=[]
    def group(id,node_id,division,path=(),examples='',label=None,heading=None):
        groups.append(dict(id=id,node=node_id,division=list(division),path=list(path),examples=examples,label=label or nodes[node_id]['label'],heading=heading))
    animal=['eukaryota','animals'];plant=['eukaryota','plants'];fungi=['eukaryota','fungi'];other=['eukaryota','other-euk']
    group('mammalia-sp-9606','humans',animal,['mammalia'],'human','Humans')
    group('rodentia','rodentia',animal,['mammalia'],'mice, rats')
    group('nonhuman-primates','primates',animal,['mammalia'],'chimpanzees, macaques, marmosets','Non-human primates')
    group('other-mammals','mammalia',animal,['mammalia'],'cattle, pigs, sheep, horses, belugas','Other mammals')
    for id,examples in [('aves','chicken'),('teleostei','zebrafish'),('amphibia','tropical clawed frog')]:group(id,id,animal,['vertebrates'],examples)
    for id,examples in [('insecta','fruit flies, silkworms, beetles, butterflies'),('nematoda','C. elegans'),('cnidaria','jellyfish-derived GFP target')]:group(id,id,animal,[],examples)
    group('poaceae','poaceae',plant,['angiosperms','monocots'],'maize, rice, wheat, sorghum, barley')
    group('arecales','arecales',plant,['angiosperms','monocots'],'oil palm')
    group('pandanales','pandanales',plant,['angiosperms','monocots'],'Freycinetia')
    group('monocots-other','monocots-other',plant,['angiosperms','monocots'],'pineapple, asparagus, yam, banana, duckweed, eelgrass')
    group('eudicots','eudicots',plant,['angiosperms'],'Arabidopsis, tomato, soybean, beans, cotton')
    group('magnoliids','magnoliids',plant,['angiosperms'],'Cinnamomum')
    group('nymphaeales','nymphaeales',plant,['angiosperms'],'water lily')
    for id,examples in [('bryophytes','mosses, liverworts'),('lycophytes','Selaginella')]:group(id,id,plant,[],examples,heading='Non-flowering land plants')
    for id,examples in [('chlorophyta','Chlamydomonas, Ostreococcus, Bathycoccus'),('klebsormidiophyceae','Klebsormidium')]:group(id,id,plant,[],examples,heading='Green-algal lineages')
    group('saccharomycotina','saccharomycotina',fungi,['ascomycota'],'Saccharomyces')
    group('schizosaccharomycetes','schizosaccharomycetes',fungi,['ascomycota'],'Schizosaccharomyces')
    group('basidiomycota','basidiomycota',fungi,[],'Rhodotorula yeast')
    for id,examples,label in [('ciliophora','Tetrahymena, Paramecium',None),('apicomplexa','malaria parasite',None),('bacillariophyta','Thalassiosira',None),('amoebozoa','Dictyostelium',None),('rhodophyta','Digenea, Chondria',None)]:group(id,id,other,[],examples,label)
    bacterial=[('pseudomonadota','E. coli, Pseudomonas, Salmonella')]
    if 'campylobacterota' in nodes:bacterial.append(('campylobacterota','Campylobacter, Helicobacter'))
    bacterial += [('bacillota','Bacillus, Staphylococcus, lactic-acid bacteria'),('actinomycetota','Streptomyces, Mycobacterium'),('cyanobacteriota','Synechocystis, Synechococcus'),('bacteroidota','Bacteroides'),('spirochaetota','Treponema'),('mycoplasmatota','Mycoplasmoides'),('chlorobiota','Chlorobaculum'),('thermodesulfobacteriota','Geobacter, Geoalkalibacter')]
    for id,examples in bacterial:group(id,id,['bacteria'],[],examples)
    for id,examples in [('methanobacteriota','Haloferax, Methanococcus, Thermococcus'),('nitrososphaerota','Nitrosopumilus'),('thermoproteota','Saccharolobus, Aeropyrum'),('nanobdellota','Nanoarchaeum')]:group(id,id,['archaea'],[],examples)
    for id,examples,label in [('duplodnaviria','lambda, P1','Tailed DNA phages'),('riboviria','coronavirus, influenza, HIV, dengue, others','RNA-virus lineages'),('floreoviria','AAV2','AAV lineage'),('ribozyviria','hepatitis delta virus','Hepatitis-delta lineage'),('rna-satellites','tobacco ringspot virus satellite RNA','RNA satellite')]:group(id,id,['viruses'],[],examples,label)
    assert len(groups)==47+int('campylobacterota' in nodes)
    specs={g['id']:g for g in groups}

    common={9606:'human',10090:'mouse',10116:'rat',9598:'chimpanzee',9544:'rhesus macaque',9483:'common marmoset',9913:'cattle',9823:'pig',4932:'budding yeast',4896:'fission yeast',5286:'Rhodotorula yeast',1423:'B. subtilis',287:'P. aeruginosa',1902:'S. coelicolor',1773:'M. tuberculosis',1148:'Synechocystis PCC 6803',2246:'H. volcanii',39152:'M. maripaludis',2287:'S. solfataricus',5888:'Paramecium',5911:'Tetrahymena',5833:'malaria parasite',44689:'social amoeba',35128:'diatom',3418604:'SARS-CoV-2',2955291:'influenza A',3418650:'HIV-1',3052464:'dengue virus',1511891:'AAV2',10710:'lambda phage',10678:'P1 phage',3635:'cotton'}
    anchors=set(common)|{9031,7955,8364,7227,6239,3702,4577,4530,4565,4513,4558,15368,3847,4081,3885,3218,3197,3055,562}
    explicit={}
    broad={}
    for m in d['coverage_mappings']:
        meta=json.loads(m['metadata_json']);old=oldrows[m['all_species_row']]
        key=old['id'];tid=meta.get('speciesId')
        meta['name']=meta['name'].replace('scientific species unresolved','species not identified')
        if not tid and m['population_id'] and populations[m['population_id']]['ncbi_taxid']:
            meta['taxonomy']='https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(populations[m['population_id']]['ncbi_taxid'])
        original=m['clade_row'].split(':',1)[1]
        if tid:
            if original=='mammalia' or original in {'rodentia','nonhuman-primates','other-mammals','mammalia-sp-9606'}:
                gid='mammalia-sp-9606' if tid==9606 else 'rodentia' if tid in {10090,10116} else 'nonhuman-primates' if tid in {9598,9544,9483} else 'other-mammals'
            else:gid={'angiosperms':'eudicots','alveolata':'ciliophora','stramenopiles':'bacillariophyta'}.get(original,original)
            if gid not in specs:raise ValueError((key,gid))
            explicit[key]=dict(old=old,gid=gid,tid=tid)
        else:
            if original=='poaceae':gid='poaceae'
            elif original=='pseudomonadota':gid='pseudomonadota'
            else:gid=original
            broad[key]=dict(old=old,gid=gid)
        meta['clade']=gid;meta['allSpeciesRow']=key
        m['_meta']=meta;m['_group']=gid;m['_key']=key

    def path(id):
        out=[]
        while id:out.insert(0,id);id=nodes[id]['parent_id']
        return out

    def index_path(g,expanded=False):
        result=([dict(id='display-'+g['heading'].lower().replace(' ','-'),label=g['heading'],source=None,rank='Display group',scientific='')] if g.get('heading') else [])+[descriptor(x) for x in g['path']]
        if expanded and g['id']=='other-mammals':
            result.append(dict(id='display-other-mammals',label='Other mammals',source=None,rank='Display group',scientific=''))
        elif expanded and (not result or result[-1]['id']!=g['node']):
            last=descriptor(g['node']);last['label']=g['label'];result.append(last)
        return result

    rows=[]
    def row(view,key,label,g,parent,kind,members=(),popids=(),common_name='',scope=False):
        lineage=path(parent)
        value=dict(id=key,label=label,displayLabel=label,kind=kind,members=list(members),common=common_name,
            group=g['division'][-1],groupLabel=nodes[g['division'][-1]]['label'],node=parent,clade=g['id'],cladeLabel=g['label'],
            displayParent=parent,displayPath=lineage,displayLineage=' → '.join(nodes[x]['label'] for x in lineage),lineageHint='',placementStatus=scope,
            indexDivision=[descriptor(x) for x in g['division']],indexPath=index_path(g,expanded=view!='clade' or scope),
            scope=scope,note='Source populations are retained at their supported resolution. Display groups do not imply equal taxonomic ranks or complete organism inventories.')
        rows.append(dict(id=view+':'+key,view=view,row_key=key,node_id=parent,population_ids_json=json.dumps(sorted(set(popids))),metadata_json=json.dumps(value,ensure_ascii=False)))
        return value

    # Model/identified views preserve each source-supported organism key. This
    # keeps policy restrictions and existing organism deep links stable.
    ordered=collections.defaultdict(list)
    for key,x in explicit.items():ordered[x['gid']].append((key,x))
    allpop=collections.defaultdict(set)
    for m in d['coverage_mappings']:
        if m['population_id']:allpop[m['_key']].add(m['population_id'])
    for g in groups:
        items=ordered[g['id']]
        if not items:raise ValueError('Empty compact group: '+g['id'])
        items.sort(key=lambda kv:(kv[1]['tid'] not in anchors,kv[1]['old'].get('common') or kv[1]['old']['label']))
        allids=[pid for key,x in items for pid in allpop[key]]
        broadids=[pid for key,x in broad.items() if x['gid']==g['id'] for pid in allpop[key]]
        row('clade',g['id'],g['label'],g,g['node'],'clade',[x['old']['label'] for key,x in items],allids+broadids,g['examples'])
        remainder=[]
        for key,x in items:
            old=x['old'];single=x['tid'] in anchors or len(items)==1
            # Preserve the actual moss/liverwort lineage in expanded views.
            parent=old['displayParent'] if g['id']=='bryophytes' else g['node']
            for pid in allpop[key]:
                p=populations[pid]
                if g['id']=='mammalia-sp-9606':p['parent_id']='primates'
                elif g['id'] in {'rodentia','nonhuman-primates','eudicots','ciliophora','pandanales','bacillariophyta'}:p['parent_id']=nodes[parent]['population_id']
            cm=common.get(x['tid']) or old.get('common') or taxonomy.get(old['label'],{}).get('curator_common_name','')
            if cm in {'RNA-virus targets','SARS-CoV-2 targets','fungal enzyme target'}:cm=common.get(x['tid'],'')
            kind='target' if x['tid'] in {12475,31504} else 'species'
            if x['tid']==12475:cm='viral target; unranked taxon'
            elif x['tid']==31504:cm='satellite RNA target'
            row('allSpecies',key,old['label'],g,parent,kind,[old['label']],allpop[key],cm)
            if single:row('species',key,old['label'],g,parent,kind,[old['label']],allpop[key],cm)
            else:remainder.append((key,x))
        if remainder:
            key=g['id']+'-other'
            row('species',key,'Other identified organisms',g,g['node'],'other',[x['old']['label'] for _,x in remainder],[pid for k,x in remainder for pid in allpop[k]],f'{len(remainder)} organisms')

    # Broad claims occupy one source-scope row at their actual ancestor. Known
    # species never inherit those tasks. A source limited to a leaf group may
    # roll up into that same leaf in Clade view, while remaining explicit later.
    for key,x in broad.items():
        if not allpop[key] and key not in {'synthetic','unknown'}:continue
        old=x['old'];gid=x['gid'];parent=old['displayParent']
        if gid in specs:g=specs[gid]
        else:
            div=['bacteria'] if parent=='bacteria' else ['archaea'] if parent=='archaea' else fungi if parent=='fungi' else plant if parent in {'plants','angiosperms'} else animal if parent in {'animals','mammalia'} else ['eukaryota'] if parent=='eukaryota' else ['viruses'] if parent=='viruses' else ['unplaced']
            g=dict(id=gid,node=parent,division=div,path=[] if parent in div else [parent],label=nodes[parent]['label'],heading=None)
        special=key in {'synthetic','unknown'}
        label='Synthetic constructs' if key=='synthetic' else 'Organism not identified' if key=='unknown' else 'Species not identified'
        source_names=sorted({m['_meta']['name'] for m in d['coverage_mappings'] if m['_key']==key})
        for view in ['clade','species','allSpecies']:
            if view=='clade' and gid in specs:continue
            row(view,key,label,g,parent,'scope' if not special else 'context',source_names,allpop[key],'',scope=not special)

    rowlookup={r['id']:json.loads(r['metadata_json']) for r in rows}
    for m in d['coverage_mappings']:
        meta=m.pop('_meta');gid=m.pop('_group');key=m.pop('_key')
        clade=gid if gid in specs else key
        model=key if 'species:'+key in rowlookup else gid+'-other'
        if not meta.get('speciesId'):model=key
        m.update(clade_row='clade:'+clade,species_row='species:'+model,all_species_row='allSpecies:'+key)
        meta.update(clade=clade,row=model,allSpeciesRow=key)
        m['metadata_json']=json.dumps(meta,ensure_ascii=False)
        taxid={'mammalia-sp-9606':9443,'nonhuman-primates':9443,'rodentia':9989,'ciliophora':5878,'bacillariophyta':2836,'pandanales':40550}.get(gid)
        if taxid:
            support=json.loads(m['supporting_json'])
            for eid in [taxonomy_evidence[taxid]]+([taxonomy_evidence[244028]] if gid=='pandanales' else []):
                if eid not in support:support.append(eid)
            m['supporting_json']=json.dumps(support)
    # Sort by the same group scaffold in all views, with ancestor-scope entries
    # after their descendants, not before unrelated branches.
    priorities={g['id']:i for i,g in enumerate(groups)}
    def row_order(r):
        v=rowlookup[r['id']];gid=v['clade']
        if gid in priorities:return (priorities[gid],1 if v['scope'] else 0,0 if v['kind']=='clade' else 1 if v['kind']=='species' else 2,v['common'] or v['label'])
        parent=v['displayParent'];desc=[i for g,i in priorities.items() if parent in path(specs[g]['node'])]
        if parent=='unplaced':return (len(groups)+1,0,0,0 if v['id']=='synthetic' else 1)
        return (max(desc)+.5 if desc else len(groups),0,0,v['label'])
    d['coverage_rows']=sorted(rows,key=lambda r:(['clade','species','allSpecies'].index(r['view']),row_order(r)))
    # Population inventories are precise for each regenerated row.
    rowmap={r['id']:r for r in d['coverage_rows']}
    assigned=collections.defaultdict(set)
    for m in d['coverage_mappings']:
        for field in ['clade_row','species_row','all_species_row']:
            if m['population_id']:assigned[m[field]].add(m['population_id'])
    for id,r in rowmap.items():r['population_ids_json']=json.dumps(sorted(assigned[id]))
    settings={x['key']:x for x in d['coverage_settings']}
    data=dict(default='clade',views=[dict(id='clade',label='Clade'),dict(id='species',label='Model species'),dict(id='allSpecies',label='Identified organisms')],groups=groups,
        description='Organisms identified in the catalogue; inventories are not exhaustive. Model species includes selected experimental and production organisms. Other records stay at their supported ancestor; sequence origin is separate from assay host.')
    settings['organismViews']=dict(key='organismViews',value_json=json.dumps(data,ensure_ascii=False))
    d['coverage_settings']=list(settings.values())
    # Retain contextual biology without stale claims of absent resolved records.
    corrected={'context-0':'Lycophytes have recorded tasks. Ferns and horsetails are separate seedless vascular branches without species-resolved mappings in this catalogue.',
        'context-2':'Dictyostelium represents Amoebozoa. CRuMs, Cryptista, Haptista, Excavata and Provora have no separately resolved task mappings in this catalogue.',
        'context-3':'Red algae have recorded tasks. Glaucophytes and Picozoa have no separately resolved task mappings in this catalogue.'}
    for n in d['coverage_notes']:
        if n['id'] in corrected:
            x=json.loads(n['payload_json']);x['why']=corrected[n['id']];n['payload_json']=json.dumps(x,ensure_ascii=False)
    ordered_populations=[];visited=set()
    def visit(pid):
        if pid in visited:return
        p=populations[pid]
        if p['parent_id']:visit(p['parent_id'])
        visited.add(pid);ordered_populations.append(p)
    for pid in populations:visit(pid)
    d['populations']=ordered_populations
    return d


if __name__=='__main__':
    file=ROOT/'data/support/cache/catalogue.json'
    data=curate(json.loads(file.read_text()))
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print('Authored organism views:',collections.Counter(r['view'] for r in data['coverage_rows']))
