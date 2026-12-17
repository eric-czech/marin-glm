"use strict";
(() => {
  const db = catalogueData;
  const idx=db.coverage.projectIndex;
  for(const [t,[name,display,alias,id]] of Object.entries(idx.species)){
    idx.species[t]={name,label:display||name,alias,id:id||'taxid-'+t,key:t,taxon_id:annotationRecords[t].taxon_id};
  }
  annotationAtlas.index=idx;
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  bindTaxonomyNotes();
  const index = rows => Object.fromEntries(rows.map(r => [r.id,r]));
  const group = (rows,key) => {const out={};for(const r of rows)(out[r[key]]??=[]).push(r);return out;};
  const sources=index(db.sources), evidence=index(db.evidence), suites=index(db.evaluations), categories=index(db.categories), populations=index(db.populations), models=index(db.models), papers=index(db.papers), metrics=index(db.metrics), projects=index(db.projects), reviews=index(db.project_reviews);
  const projectsByReview=Object.fromEntries(db.projects.map(p=>[p.review_id,p]));
  const projectMemberships=group(db.project_review_evaluations.filter(r=>projectsByReview[r.review_id]&&["defines","successor-release"].includes(r.relation)),"evaluation_id");
  const taskProjectIds=ids=>[...new Set(ids.flatMap(id=>(projectMemberships[id]??[]).map(r=>projectsByReview[r.review_id].id)))];
  const taskCategories=group(db.task_categories,"task_id"), taskPops=group(db.task_populations,"task_id"), memberships=group(db.evaluation_tasks,"task_id"), protocols=group(db.protocols,"task_id"), variants=group(db.variants,"task_id"), counts=group(db.counts,"task_id"), uses=group(db.model_evaluations,"task_id"), metricLinks=group(db.protocol_metrics,"protocol_id"), fields=group(db.field_evidence,"entity_id");
  const coverageByTask=index(db.coverage.tasks);
  const protocolCategories=group(db.protocol_categories,"protocol_id");
  const protocolTraining=group(db.protocol_training_components,'protocol_id'),trainingColumns=index(db.coverage.trainingFeatures);
  const protocolReviews=group(db.protocol_field_reviews,"protocol_id"),collectionUses=group(db.model_collection_evaluations,"evaluation_id");
  const outputByTask=Object.fromEntries(db.task_outputs.map(r=>[r.task_id,r]));
  const featureScopes=group(db.task_feature_scopes,'task_id');
  const trackCounts=Object.fromEntries(db.task_track_counts.map(r=>[r.task_id,r.tracks]));
  const statusNames={"artifact-audited":"Paper and selected artifacts","paper-audited":"Paper and methods","source-limited":"Source-limited definition","audited":"Sources reviewed"};
  const resources=index(db.data_resources),taskResources=group(db.task_resources,'task_id'),collectionResources=group(db.evaluation_resources,'evaluation_id');
  const sourceLimits=group(db.source_limits,'entity_id'),sourceReviews=group(db.source_reviews,'entity_id');
  db.evidence.forEach((e,i)=>e.number=i+1);
  const cite = id => {const e=evidence[id];return e?`<a class="citation" href="${esc(e.url)}" target="_blank" rel="noopener" title="${esc(e.locator+': '+e.statement)}" aria-label="Source ${e.number}: ${esc(e.locator)}">[${e.number}]</a>`:"";};
  const citations = ids => [...new Set(ids.filter(Boolean))].map(cite).join("");
  const tags = (values,cls="") => values.map(v=>`<span class="tag ${cls}">${esc(v)}</span>`).join("");
  const fieldEvidence = (id,field,fallback) => {const rows=(fields[id]??[]).filter(r=>r.field===field);return citations(rows.length?rows.map(r=>r.evidence_id):[fallback]);};
  const ancestors = id => coveragePopulationIds(id,populations,db.coverage.populationGroups);
  const categoryNames=(t,dimension)=>t._cats.filter(id=>categories[id].dimension===dimension).map(id=>categories[id].name);
  const taskList=db.tasks.map(t=>{
    // Feature scope is derived once, including protocol/population qualifiers.
    t._cats=[...new Set([...(taskCategories[t.id]??[]).map(r=>r.category_id).filter(id=>categories[id].dimension!=='region'),...coverageByTask[t.id].features.filter(id=>categories[id])])];
    t._protocols=protocols[t.id]??[];
    t._output=outputByTask[t.id];t._outputLabel=categories[t._output.category_id].name;
    const mapped=coverageByTask[t.id].mappings.filter(m=>m.population&&m.evaluated).map(m=>m.population);
    t._pops=[...new Set(mapped.flatMap(ancestors))];
    t._uses=uses[t.id]??[];
    t._original=t._uses.some(r=>r.model_id==="evo2"&&r.provenance==="original-paper");
    t._external=t._uses.some(r=>r.model_id==="evo2"&&r.provenance==="external-evaluation");
    t._suites=(memberships[t.id]??[]).map(r=>r.evaluation_id);
    t._collectionNames=t._suites.map(id=>suites[id].name);
    t._collectionLabels=Object.fromEntries(t._suites.map(id=>[id,suites[id].name]));
    t._collectionUses=t._suites.flatMap(id=>collectionUses[id]??[]);
    t._collectionModelNames=[...new Set(t._collectionUses.map(u=>models[u.model_id].name))];
    t._modelNames=[...new Set(t._uses.map(u=>models[u.model_id].name))];
    t._protocolSources=Object.fromEntries(t._protocols.map(p=>{const us=t._uses.filter(u=>u.protocol_id===p.id);return [p.id,{models:[...new Set(us.map(u=>models[u.model_id].name))],papers:[...new Set(us.map(u=>{const paper=papers[u.paper_id],model=db.models.find(m=>m.paper_id===paper.id);return (model?.name??paper.title)+` (${paper.year})`;}))]}];}));
    t._training=coverageByTask[t.id].trainingComponents.map(id=>trainingColumns[id]);
    const paperIds=[...new Set(t._uses.map(u=>u.paper_id).concat(t._suites.map(id=>suites[id].paper_id)).filter(Boolean))];
    t._paperNames=paperIds.map(id=>{const p=papers[id];const model=db.models.find(m=>m.paper_id===id);return (model?.name??p.title)+` (${p.year})`;});
    t._projects=taskProjectIds(t._suites);
    t._search=[t.id,t.name,t.dataset_name,t.target,t.description,t.task_type,t.label_basis,t.input_description,t.limitations,...t._cats.map(k=>categories[k].name),...t._pops.map(k=>populations[k].name),...t._suites.map(k=>suites[k].name),...t._projects.map(k=>projects[k].name),...t._training.map(f=>f.stageLabel+' '+f.group+' '+f.label),...(protocols[t.id]??[]).map(p=>[p.name,p.adaptation,p.model_interface,p.split_rule,p.notes].join(" ")),...t._uses.map(u=>models[u.model_id].name)].join(" ").toLowerCase();
    return t;
  }).sort((a,b)=>a.name.localeCompare(b.name));
  const tasks=index(taskList);
  const sidebar=createSectionSidebar();
  const siteTitle=document.title;
  const trainingPlan=$("training-plan-page").content;
  let state={}, matching=[];
  const coverageMatrix=createCoverageMatrix($("coverage-view"),db.coverage,tasks,populations,changes=>setState({...state,...changes}));
  const splitsExplorer=createSplitsExplorer($("other-view"),{db,esc,cite,tasks,protocols,renderReferences},next=>setState(next));
  const derivedEvaluations=createDerivedEvaluations($("other-view"),{db,esc,tasks});
  const filterKeys=["q","application","population","capability","region","output","suite","project"];
  const additionalFilterKeys=["application","capability","output","project"];
  const filterNames={q:"Search",suite:"Collection",population:"Organism",region:"Source feature",application:"Application",capability:"Model capability",output:"Output type",project:"Benchmark project",task:"Task",cellRow:"Selected cell"};
  const controls={q:"search",application:"application",population:"population",capability:"capability",region:"region",output:"output",suite:"suite",project:"project"};
  const option=(value,label)=>{const el=document.createElement("option");el.value=value;el.textContent=label;return el;};
  for(const dim of ["application","capability","output"]){for(const r of db.categories.filter(r=>r.dimension===dim).sort((a,b)=>a.name.localeCompare(b.name))){const total=taskList.filter(t=>t._cats.includes(r.id)).length;$(dim).append(option(r.id,r.name+` (${total})`));}}
  for(const g of db.coverage.featureGroups){const optgroup=document.createElement('optgroup');optgroup.label=g.label;for(const id of g.ids){const r=categories[id];if(r)optgroup.append(option(id,r.name+` (${taskList.filter(t=>t._cats.includes(id)).length})`));}$('region').append(optgroup);}
  const organism=$("population"),taxonomy=annotationAtlas.taxonomy;
  const evaluatedSpecies=new Set(db.coverage.tasks.flatMap(t=>t.mappings.filter(m=>m.evaluated&&m.speciesId).map(m=>m.speciesId)));
  const namedTaxa=idx.taxa.filter(t=>t.ids.some(id=>evaluatedSpecies.has(id)));
  const namedBranches=[...new Set(namedTaxa.map(t=>t.branch))];
  organism.insertAdjacentHTML('beforeend',taxonomyOptions(idx,taxonomy,esc,namedBranches));
  for(const t of namedTaxa.toReversed()){
    const branch=organism.querySelector(`option[value="branch:${CSS.escape(t.branch)}"]`);
    branch.after(option("taxon:"+t.taxon_id,"　"+t.label+" (taxon)"));
  }
  const sourcePopulations=document.createElement('optgroup');
  sourcePopulations.label='Published organism and cohort names';
  for(const p of [...db.populations].sort((a,b)=>a.name.localeCompare(b.name))){
    sourcePopulations.append(option(p.id,p.name));
  }
  organism.append(sourcePopulations);
  for(const s of [...db.evaluations].sort((a,b)=>a.name.localeCompare(b.name)))$("suite").append(option(s.id,s.name));
  for(const p of [...db.projects].sort((a,b)=>a.name.localeCompare(b.name)))$("project").append(option(p.id,p.name));
  $("updated").textContent=db.metadata.find(r=>r.key==="updated")?.value??"";

  function readState(){
    const previous=state,params=new URLSearchParams(location.hash.slice(1));
    if(params.get("subset")==="excluded"){params.set("subset","reserved");history.replaceState(null,"","#"+params);}
    // Retired provenance links must not retain an invisible filter.
    if(params.has("evo")){params.delete("evo");history.replaceState(null,"","#"+params);}
    if(params.get("view")==="splits"){
      params.set("view","reports");
      params.set("report","splits");
      history.replaceState(null,"","#"+params);
    }
    if(params.get("view")==="plan"&&params.has("step")){
      params.set("view","evaluations");
      params.set("evalView","derived");
      params.delete("step");
      history.replaceState(null,"","#"+params);
    }
    for(const key of ['branch','population']){
      const value=params.get(key);
      if(!value||(key==='population'&&!value.startsWith('branch:')))continue;
      const resolved=taxonomyScope(value,taxonomy);
      if(value!==resolved){
        params.set(key,resolved);
        history.replaceState(null,"","#"+params);
      }
    }
    state=params.size?Object.fromEntries(params):{view:"plan"};
    // Section links affect scroll position independently of view state.
    delete state.section;
    if(state.sort==="evo"){delete state.sort;delete state.dir;}
    if(state.task==="deepd-annotation-human")state={view:"evaluations",mode:"tasks",suite:"deepd-evals",q:"human routing probe"};
    if(state.cellFeature){
      const oldFeature=db.coverage.features.some(f=>f.id===state.cellFeature);
      const projectFeature=db.coverage.genomicFeatures.some(f=>f.id===state.cellFeature);
      if(projectFeature||oldFeature)state.featureDetail="individual";
      if(oldFeature&&!projectFeature){
        // Detailed source-feature bookmarks retain the same cohort as a source filter.
        state.region=state.region||state.cellFeature;
        state.cellFeature="*";
      }
    }
    delete state.status;
    if(["projects","models","papers"].includes(state.view)){state.sourceView=state.view;state.view="sources";}
    if(!["projects","models","papers","providers"].includes(state.sourceView))state.sourceView="models";
    const redirect=db.task_redirects.find(r=>r.id===state.task);
    if(redirect){state.suite=redirect.evaluation_id;if(redirect.replacement_task_id){state.task=redirect.replacement_task_id;state.mode="tasks";}else{delete state.task;state.mode="collections";}}
    if(!["evaluations","annotations","taxonomy","data","architecture","reports","sources","plan"].includes(state.view))state.view="evaluations";
    if(state.view!=="evaluations"||state.evalView!=="derived")delete state.evalView;
    if(state.view!=="reports"||!reports.some(r=>r.id===state.report))delete state.report;
    if(!["coverage","tasks","collections"].includes(state.mode))state.mode=state.task?"tasks":"coverage";
    // Preserve saved links from before the taxonomy migration.
    if(['units','clades'].includes(state.taxonDetail))state.taxonDetail='taxa';
    function migrateRow(row){
      row=row.replace(/^(unit|clade)-/,'taxon-').replace(/^viral-(dna|rna)$/,(_,v)=>(state.taxonDetail==='taxa'?'taxon-':'group-')+'viral-'+v);
      const taxonRow=row.match(/^(taxon|group)-(.+)$/);
      if(taxonRow){
        const [,prefix,id]=taxonRow;
        return prefix+'-'+(taxonomy.redirects.taxa[id]||id);
      }
      const redirect=row.startsWith('branch-')?taxonomy.redirects.scopes[row.slice(7)]:undefined;
      return redirect?.startsWith('branch:')?'branch-'+redirect.slice(7):row;
    }
    if(state.cellRow)state.cellRow=migrateRow(state.cellRow);
    if(state.cellRow?.startsWith('branch-')&&!idx.paths[state.cellRow.slice(7)]){
      delete state.cellRow;delete state.cellFeature;
    }
    if(state.expandedRows)state.expandedRows=state.expandedRows.split(',').map(migrateRow).join(',');
    if(state.cellRow?.startsWith('pool-')){delete state.cellRow;delete state.cellFeature;}
    if(!matrixView(state.taxonDetail))state.taxonDetail=state.evalView==='derived'?'allSpecies':'mixed';
    if(state.view==='evaluations' && state.cellRow && !state.expandedRows && state.taxonDetail!==branchLayout.id){
      const idx=db.coverage.projectIndex;
      if(idx.rows.some(r=>r.id===state.cellRow)){ if(!idx.taxa.some(r=>r.id===state.cellRow))state.taxonDetail='mixed'; }
      else if(idx.taxa.some(r=>r.id===state.cellRow))state.taxonDetail='taxa';
      else if(Object.values(idx.species).some(s=>s.id===state.cellRow))state.taxonDetail='allSpecies';
      else {
        const mapped=new Set(db.coverage.tasks.flatMap(t=>t.mappings.filter(m=>[m.row,m.sourceGroup].includes(state.cellRow)).map(m=>m.projectRow)));
        if(mapped.size===1){state.cellRow=[...mapped][0];state.taxonDetail='mixed';}
      }
    }
    for(const key of filterKeys)$(controls[key]).value=state[key]??"";
    // Reveal active secondary controls on shared links and history navigation.
    if(additionalFilterKeys.some(key=>state[key]&&state[key]!==previous[key]))$("more-filters").open=true;
    render();
    if(state.view==='taxonomy'&&!taxonomyDetailKeys.some(key=>state[key])){
      const section=taxonomySections.find(({id})=>id===state.taxonomySection);
      if(section)sidebar.jumpTo(section.target);
      else if(previous.view!=='taxonomy'||previous.taxonomySection)window.scrollTo(0,0);
    }
    const reportEntry=state.view==="reports" && (state.report!=="splits"||!splitDestination(state));
    const reportChanged=state.view!==previous.view||state.report!==previous.report;
    const switchedEvaluationSection=state.view==="evaluations"&&previous.view==="evaluations"&&
      state.evalView!==previous.evalView&&!state.task&&!state.cellRow;
    if((reportEntry&&reportChanged)||switchedEvaluationSection){
      if(previous.view){
        $("page-title").tabIndex=-1;
        $("page-title").focus({preventScroll:true});
      }
      window.scrollTo(0,0);
    }
    if(params.has('section'))sidebar.jumpTo(params.get('section'));
  }
  function setState(next){const params=new URLSearchParams(Object.entries(next).filter(([,v])=>v));const hash=params.toString();if(location.hash.slice(1)!==hash)history.pushState(null,"","#"+hash);readState();}
  function jumpToPageTitle(){
    $('page-title').tabIndex=-1;
    $('page-title').focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  $('section-navigation').addEventListener('click',e=>{
    const a=e.target.closest('a');
    if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    e.preventDefault();
    sidebar.dismiss();
    const next=new URLSearchParams(a.hash.slice(1));
    if(state.view==='taxonomy'&&a.dataset.sectionTarget){
      const params=new URLSearchParams(location.hash.slice(1));
      const section=next.get('taxonomySection');
      params.set('taxonomySection',section);
      params.delete('section');
      for(const key of taxonomyDetailKeys)params.delete(key);
      if(location.hash.slice(1)!==params.toString())history.pushState(null,'','#'+params);
      state.taxonomySection=section;
      sidebar.jumpTo(a.dataset.sectionTarget);
      return;
    }
    if(a.hasAttribute('aria-current')){
      const params=new URLSearchParams(location.hash.slice(1));
      if(params.has('section')){
        params.delete('section');
        history.pushState(null,'',params.size?'#'+params:location.pathname+location.search);
      }
      jumpToPageTitle();
    }else{
      setState(Object.fromEntries(next));
      if(state.report!=='splits'||!splitDestination(state))jumpToPageTitle();
    }
  });
  document.querySelector('.skip').addEventListener('click',e=>{
    e.preventDefault();$('page-title').tabIndex=-1;$('page-title').focus();
  });
  function fromControls(){const next={view:"evaluations",mode:state.mode,taxonDetail:state.taxonDetail,featureDetail:state.featureDetail,sort:state.sort,dir:state.dir,perPage:state.perPage};for(const key of filterKeys)next[key]=$(controls[key]).value;setState(next);}
  $("filters").addEventListener("submit",e=>e.preventDefault());
  // Search already renders on input. Rendering on blur would replace the
  // sidebar link between pointerdown and click.
  $("filters").addEventListener("change",e=>{if(e.target!==$("search"))fromControls();});
  $("search").addEventListener("input",()=>{const next={...state,q:$("search").value,task:"",cellRow:"",cellFeature:"",open:"",page:""};history.replaceState(null,"","#"+new URLSearchParams(Object.entries(next).filter(([,v])=>v)));state=next;render();});
  $("filters").addEventListener("reset",e=>{e.preventDefault();$("more-filters").open=false;const next={view:"evaluations"};for(const key of ["mode","taxonDetail","featureDetail","sort","dir","perPage"])next[key]=state[key];setState(next);});
  $("page-size").addEventListener("change",()=>setState({...state,perPage:$("page-size").value,page:""}));
  function changePage(page){setState({...state,page:String(Math.max(1,page))});$('table-tools').scrollIntoView({block:'start'});}
  $("previous-page").addEventListener("click",()=>changePage(Number(state.page||1)-1));
  $("next-page").addEventListener("click",()=>changePage(Number(state.page||1)+1));
  window.addEventListener('hashchange',e=>{
    const before=new URLSearchParams(new URL(e.oldURL).hash.slice(1));
    const after=new URLSearchParams(location.hash.slice(1));
    const section=after.get('section');
    if(before.get('section')!==section){
      for(const params of [before,after]){
        params.delete('section');
        if(!params.size)params.set('view','plan');
        params.sort();
      }
      if(before.toString()===after.toString()){
        if(section)sidebar.jumpTo(section);
        else jumpToPageTitle();
        return;
      }
    }
    readState();
  });
  document.addEventListener("click",e=>{const button=e.target.closest("button[data-task],button[data-suite]");if(button?.dataset.task)setState({view:"evaluations",task:button.dataset.task,mode:"tasks"});if(button?.dataset.suite)setState({...state,view:"evaluations",evalView:"",suite:button.dataset.suite,mode:"tasks",task:"",page:"",open:""});});
  document.addEventListener("click",e=>{const button=e.target.closest("button[data-clear-filter]");if(button){const next={...state,page:"",cellRow:"",cellFeature:"",open:""};delete next[button.dataset.clearFilter];setState(next);}});
  $("results").addEventListener("click",e=>{
    const sort=e.target.closest('[data-sort]');if(sort){setState({...state,sort:sort.dataset.sort,dir:(state.sort||'name')===sort.dataset.sort&&state.dir!=="desc"?"desc":"asc",page:""});return;}
    const pager=e.target.closest('[data-page-change]');if(pager){changePage(Number(state.page||1)+Number(pager.dataset.pageChange));return;}
    const button=e.target.closest('[data-expand-task],[data-expand-suite]');if(!button)return;
    const id=button.dataset.expandTask||button.dataset.expandSuite;
    state={...state,open:state.open===id?'':id};
    history.replaceState(null,'','#'+new URLSearchParams(Object.entries(state).filter(([,v])=>v)));
    if(state.mode==='collections')renderCollectionTable();else renderTaskTable();
    const restored=document.querySelector(`[${button.dataset.expandTask?'data-expand-task':'data-expand-suite'}="${CSS.escape(id)}"]`);
    restored?.focus({preventScroll:true});
  });

  function match(t){
    if(state.task&&t.id!==state.task)return false;
    if(state.q&&!state.q.toLowerCase().trim().split(/\s+/).every(word=>t._search.includes(word)))return false;
    for(const dim of ["application","capability","region","output"])if(state[dim]&&!t._cats.includes(state[dim]))return false;
    if(state.population&&!state.population.includes(':')&&!t._pops.includes(state.population))return false;
    if((state.region||state.population||state.suite)&&
       !evaluationMappings(coverageByTask[t.id],populations,db.coverage,state).length)return false;
    if(state.suite&&!t._suites.includes(state.suite))return false;
    if(state.project&&!t._projects.includes(state.project))return false;
    return true;
  }
  function render(){
    for(const a of document.querySelectorAll("#navigation a")){if(a.dataset.view===state.view)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");}
    const inEvaluations=state.view==="evaluations";
    const inPlanning=state.view==="plan";
    const publicEvaluations=inEvaluations&&state.evalView!=="derived";
    const inDerived=inEvaluations&&!publicEvaluations;
    const titles={data:"Data",taxonomy:"Taxonomy",annotations:"Annotations",architecture:"Architecture",reports:"Reports",evaluations:"Evaluations",sources:"Sources",plan:"Planning"};
    const descriptions={data:"Estimated unique windows and single-base tokens with qualifying annotations. Published evaluations are omitted. Potential training includes all species outside the reserved groups. No training dataset has been selected.",annotations:"Coverage of twelve functional classes. Reserved species are held out of training for evaluation. T4 excludes individual annotation records from use as positive labels.",architecture:"Genomic annotation across species and the language model that supports it.",evaluations:inDerived?"Find annotations that can support evaluations on held-out species. ID species support development. OD species are reserved for final evaluation.":"Browse published tasks, coverage, and collections. Filters apply to all three views.",sources:"Annotation providers, model and benchmark papers, model specifications, and dedicated benchmark projects with documented independent use.",plan:"Work in progress"};
    const report=reports.find(r=>r.id===state.report);
    const planningTitle=inPlanning?trainingPlan.firstElementChild.querySelector(":scope > h1:first-child")?.textContent:undefined;
    $("page-title").textContent=planningTitle??report?.title??titles[state.view];
    $("page-description").textContent=report?.description??descriptions[state.view]??"";
    $("page-description").hidden=!$("page-description").textContent;
    $("page-description").classList.toggle("planning-status",inPlanning);
    $("updated-label").textContent=inPlanning?"Last updated":"Updated";
    $("catalogue-footer-note").hidden=inPlanning;
    $("report-back").hidden=!report;
    $("evaluation-sections").hidden=!inEvaluations;
    for(const [id,active] of [["public-evaluations",publicEvaluations],["derived-evaluations",inDerived]]){
      if(active)$(id).setAttribute("aria-current","page");else $(id).removeAttribute("aria-current");
    }
    document.title=state.view==="reports"?$("page-title").textContent+" · marin-glm":siteTitle;
    $("coverage").hidden=inDerived||["plan","architecture","annotations","taxonomy","data","reports"].includes(state.view)||(state.view==="sources"&&state.sourceView==="providers");
    let subpages=[],current='',label='Section pages';
    if(state.view==='sources'){
      current=state.sourceView;label='Sources pages';
      subpages=[['models','Models'],['papers','Papers'],['projects','Projects'],['providers','Annotations']].map(([id,name])=>({id,name,href:'#view=sources&sourceView='+id}));
    }else if(state.view==='data'){
      current='volume';label='Data';
      subpages=[{id:current,name:'Windows and tokens',href:'#view=data'}];
    }else if(state.view==='taxonomy'){
      current=taxonomySections.find(({id})=>id===state.taxonomySection)?.id??'overview';
      label='Taxonomy sections';
      subpages=taxonomySections.map(section=>({
        ...section,href:'#view=taxonomy&taxonomySection='+section.id
      }));
    }else if(state.view==='annotations'){
      current='coverage';label='Annotations pages';
      subpages=[{id:current,name:'Annotation coverage',href:'#view=annotations'}];
    }else if(inDerived){
      current='derived';label='Derived Evaluations';
      subpages=[{id:current,name:'Evaluation coverage',href:'#view=evaluations&evalView=derived'}];
    }else if(publicEvaluations){
      current=state.mode;label='Public evaluation views';
      subpages=[['coverage','Coverage'],['tasks','Tasks'],['collections','Collections']].map(([id,name])=>{
        const params=new URLSearchParams(location.hash.slice(1));
        params.set('view','evaluations');params.set('mode',id);params.delete('page');params.delete('section');
        return {id,name,href:'#'+params};
      });
    }else if(state.view==='plan'){
      current='plan';label='Planning contents';
      subpages=[{id:current,name:$("page-title").textContent,href:'#view=plan'}];
    }else if(state.view==='architecture'){
      current=state.archView==='base'?'base':'classifier';label='Architecture pages';
      subpages=[['classifier','Genomic annotation classifier'],['base','Base language model']].map(([id,name])=>({id,name,href:'#view=architecture&archView='+id}));
    }else if(state.view==='reports'){
      if(state.report==='splits'){
        current=splitSection(state);label='Report sections';
        subpages=[['strategies','Splitting strategies'],['contamination','Partition overlap'],['checks','Release-level checks']]
          .map(([id,name])=>({id,name,href:reportHref('splits',{splitSection:id})}));
      }else{
        current=state.report??'reports';label='Reports';
        subpages=[{id:'reports',name:'All reports',href:reportHref()},...reports.map(r=>({id:r.id,name:r.title,href:reportHref(r.id)}))];
      }
    }
    $("coverage").textContent=`${db.models.filter(m=>m.scope==="primary").length} primary models · ${db.projects.length} benchmark projects · ${db.papers.length} paper/report sources · ${db.evaluations.length} collections · ${taskList.length} task/panel records · ${db.evidence.length} evidence records. Updated ${$("updated").textContent}.`;
    $("eval-view").hidden=!publicEvaluations;$("other-view").hidden=publicEvaluations;
    if(publicEvaluations){
      $("other-view").replaceChildren();
      renderEvaluations();
    }else{
      coverageMatrix.close();
      renderOther();
    }
    sidebar.render(subpages,current,label,$(publicEvaluations?"eval-view":"other-view"),state.view);
  }
  function renderEvaluations(){
    const active=[...filterKeys,"task","cellRow"].filter(k=>state[k]);
    const cellLabel=()=>{const r=coverageMatrix.getCell()?.organism,f=[...db.coverage.genomicFeatures,...db.coverage.trainingFeatures].find(f=>f.id===state.cellFeature);return (r?.displayLabel||state.cellRow)+(f?' × '+f.label:' — all features');};
    $("active-filters").hidden=!active.length;
    $("clear-filters").disabled=!active.length;
    const secondaryCount=additionalFilterKeys.filter(key=>state[key]).length;
    $("more-filter-count").hidden=!secondaryCount;
    $("more-filter-count").textContent=secondaryCount?`(${secondaryCount} active)`:"";
    $("active-filters").innerHTML=active.map(k=>{
      const control=controls[k]&&$(controls[k]);
      let value=k==='cellRow'?cellLabel():k==="task"?tasks[state[k]]?.name??state[k]:control?.tagName==="SELECT"?control.selectedOptions[0]?.textContent??state[k]:state[k];
      if(k==="population")value=value.trim();
      const name=filterNames[k];
      return `<button type="button" class="secondary" data-clear-filter="${esc(k)}" aria-label="Remove ${esc(name)} filter: ${esc(value)}">${esc(name)}: ${esc(value)} ×</button>`;
    }).join(" ");
    const capability=categories[state.capability];$("capability-definition").hidden=!capability;
    $("capability-definition").textContent=capability?capability.name+': '+capability.definition+' '+capability.accommodation:'';
    const output=categories[state.output];$("output-definition").hidden=!output;$("output-definition").textContent=output?output.name+": "+output.definition:"";
    const base=taskList.filter(match);
    const coverage=coverageMatrix.render(state,base,!filterKeys.some(k=>state[k])&&!state.task);
    matching=coverage.tasks;
    const coverageMode=state.mode==='coverage';
    $("coverage-view").hidden=!coverageMode;
    if(!coverageMode)coverageMatrix.close();
    $("result-count").textContent=`${matching.length} matching records`+(coverageMode?` · ${coverage.rows} rows · ${coverage.associations.toLocaleString()} markers`:'');
    if(state.mode==='collections')renderCollectionTable();else renderTaskTable();
  }
  function pageSlice(items){
    const size=[25,50,100,250].includes(Number(state.perPage))?Number(state.perPage):100;
    const opened=items.findIndex(t=>t.id===(state.open||state.task));
    const requested=state.page?Number(state.page):opened>=0?Math.floor(opened/size)+1:1;
    const pages=Math.max(1,Math.ceil(items.length/size)),page=Math.min(pages,Math.max(1,requested||1));
    state.page=String(page);$('page-size').value=String(size);
    $('previous-page').disabled=page===1;$('next-page').disabled=page===pages;
    $('page-number').textContent=`${page} / ${pages}`;
    $('table-count').textContent=items.length?`${(page-1)*size+1}–${Math.min(page*size,items.length)} of ${items.length} ${state.mode==='collections'?'collections':'tasks'}`:'No matching records';
    return items.slice((page-1)*size,page*size);
  }
  const brief=(values,max=2)=>{const unique=[...new Set(values)];return unique.length?`<span title="${esc(unique.join('; '))}">${esc(unique.slice(0,max).join('; '))}${unique.length>max?' +'+(unique.length-max):''}</span>`:'';};
  const referenceGenome=r=>/^https:\/\/www\.ncbi\.nlm\.nih\.gov\/datasets\/genome\//.test(r.url);
  const resourceLabel=r=>(r.host==='huggingface'?'HF':r.host==='github'?'GH':r.host==='zenodo'?'Zenodo':referenceGenome(r)?'NCBI':'Source')+' '+({dataset:'data',manifest:'manifest','evaluation-code':'code',results:'results'}[r.kind]);
  function resourceContext(r){
    if(referenceGenome(r))return r.title.replace(/\s*\/\s*GC[AF]_\d+\.\d+$/,'');
    // Put file names before long repository paths so split/shard differences
    // remain visible in the compact column. Full titles stay in the tooltip.
    const repository=r.url.match(/^https:\/\/(?:huggingface\.co\/(?:datasets\/)?|github\.com\/)([^/]+\/[^/]+)/)?.[1];
    const name=repository&&r.title.startsWith(repository)?r.title.slice(repository.length).replace(/^[\s/:]+/,'')||repository:r.title;
    const file=name.match(/^(.*)\/([^/]+\.(?:csv|tsv|parquet|json|npz|zip|gz|md|py|fa|fasta|bed|xlsx))$/i);
    return file?file[2]+' · '+file[1]:name;
  }
  function resourceLinks(links){
    // Multiple source associations can refer to the same destination. Preserve
    // their provenance in details, but show each destination/kind once here.
    const rows=[...new Map(links.map(l=>resources[l.resource_id]).filter(Boolean).map(r=>[r.kind+'\n'+r.url,r])).values()];
    const ordered=rows.sort((a,b)=>['dataset','manifest','evaluation-code','results'].indexOf(a.kind)-['dataset','manifest','evaluation-code','results'].indexOf(b.kind));
    const groups=new Map();
    for(const r of ordered.slice(0,3)){
      const label=referenceGenome(r)?'NCBI reference genomes':resourceLabel(r);
      if(!groups.has(label))groups.set(label,[]);
      groups.get(label).push(r);
    }
    return ordered.length?'<div class="data-links">'+[...groups].map(([label,items])=>`<div class="data-link-group"><span class="resource-kind">${esc(label)}</span>`+items.map(r=>`<a href="${esc(r.url)}" target="_blank" rel="noopener" aria-label="${esc(resourceLabel(r)+': '+r.title)}" title="${esc(r.title+'; '+r.availability+'; '+r.notes)}">${esc(resourceContext(r))}</a>`).join('')+'</div>').join('')+(ordered.length>3?`<small>+${ordered.length-3} in details</small>`:'')+'</div>':'<span class="muted">Source citations</span>';
  }
  function resourceDetails(links){
    if(!links.length)return '';
    return '<h4>Data and evaluation resources</h4><div class="table-wrap"><table class="resource-table"><thead><tr><th>Resource</th><th>Use / availability</th><th>Scope</th></tr></thead><tbody>'+links.map(l=>{const r=resources[l.resource_id];return `<tr><td><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a>${cite(l.evidence_id)}<br><span class="muted">${esc(resourceLabel(r))}${r.revision?' · '+esc(r.revision):''}</span></td><td>${esc(l.relation.replaceAll('-',' '))}<br>${esc(r.availability)}</td><td>${esc([...new Set([l.note,r.notes].filter(Boolean).map(s=>s.trim()))].join(" "))}</td></tr>`;}).join('')+'</tbody></table></div>';
  }
  function reviewDetails(table,id){
    const review=(sourceReviews[id]??[]).find(r=>r.entity_table===table),limits=(sourceLimits[id]??[]).filter(r=>r.entity_table===table);
    return (limits.length?'<h4>Source limits</h4><ul class="source-limits">'+limits.map(l=>`<li><strong>${esc(l.field.replaceAll('_',' '))} — ${esc(l.reason.replaceAll('-',' '))}.</strong> ${esc(l.detail)}${cite(l.evidence_id)}</li>`).join('')+'</ul>':'')+(review?`<details class="source-review"><summary>Source review completed ${esc(review.reviewed)}</summary><p>${esc(review.scope)}${citations(JSON.parse(review.evidence_ids_json))}</p>${review.limitations?'<p>'+esc(review.limitations)+'</p>':''}</details>`:'');
  }
  const originNames=t=>[...new Set(evaluationMappings(coverageByTask[t.id],populations,db.coverage,state).filter(m=>m.population).map(m=>populations[m.population].name))];
  function sorted(items,value){const key=state.sort||'name',direction=state.dir==='desc'?-1:1;return [...items].sort((a,b)=>direction*String(value(a,key)).localeCompare(String(value(b,key)),undefined,{numeric:true})||a.id.localeCompare(b.id));}
  function column(label,key){return `<th scope="col" aria-sort="${(state.sort||'name')===key?(state.dir==='desc'?'descending':'ascending'):'none'}"><button type="button" class="sort-button" data-sort="${key}">${esc(label)}${(state.sort||'name')===key?(state.dir==='desc'?' (desc)':' (asc)'):''}</button></th>`;}
  function renderTaskTable(){
    const value=(t,key)=>key==='suite'?t._suites.map(k=>suites[k].name).sort().join('; '):key==='organism'?originNames(t).join('; '):key==='type'?t._outputLabel:key==='status'?statusNames[t.status]:t.name;
    const visible=pageSlice(sorted(matching,value));
    const open=state.open||state.task;
    const shortStatus={'artifact-audited':'Artifacts','paper-audited':'Paper / methods','source-limited':'Source limits'};
    const body=visible.map(t=>{
      const expanded=open===t.id;
      return `<tr class="compact-task-row" data-id="${esc(t.id)}"><td><button type="button" class="task-toggle" data-expand-task="${esc(t.id)}" aria-expanded="${expanded}" aria-controls="detail-${esc(t.id)}" title="${esc(t.dataset_name)}">${esc(t.name)}</button></td><td>${brief(t._suites.map(k=>suites[k].name))}</td><td>${brief(originNames(t))||'Taxa not specified by source'}${coverageByTask[t.id].protein?'<small>Protein-only reference</small>':''}</td><td title="${esc(t._output.scoring_unit)}">${esc(t._outputLabel)}${t._output.status!=='supported'?'<small>'+esc('Source qualification; see details')+'</small>':''}<small>${esc(t.task_type)}</small></td><td>${resourceLinks(taskResources[t.id]??[])}</td><td class="evidence-status" title="${esc(statusNames[t.status])}">${esc(shortStatus[t.status])}</td></tr><tr id="detail-${esc(t.id)}" class="task-detail-row" ${expanded?'':'hidden'}><td colspan="6" class="task-detail-cell"><div class="detail-body">${expanded?renderTaskDetail(t):''}</div></td></tr>`;
    }).join('');
    $('results').innerHTML=visible.length?'<div class="table-wrap"><table class="compact-table tasks-table"><thead><tr>'+column('Task','name')+column('Collection','suite')+column('Organisms / targets','organism')+column('Output type','type')+'<th scope="col">Data / code</th>'+column('Evidence','status')+'</tr></thead><tbody>'+body+'</tbody></table></div>'+bottomPager():'<p class="empty">No matching tasks. Missing source metadata can exclude a task.</p>';
  }
  function bottomPager(){return `<div class="result-pager"><button type="button" class="secondary" data-page-change="-1" ${$('previous-page').disabled?'disabled':''}>Previous</button><span>${esc($('page-number').textContent)}</span><button type="button" class="secondary" data-page-change="1" ${$('next-page').disabled?'disabled':''}>Next</button></div>`;}
  function renderCollectionTable(){
    const matchedIds=new Set(matching.map(t=>t.id)),filtered=filterKeys.some(k=>state[k])||state.task||state.cellRow;
    const items=db.evaluations.filter(s=>((!filtered&&!state.suite)||state.suite===s.id||db.evaluation_tasks.some(r=>r.evaluation_id===s.id&&matchedIds.has(r.task_id))||(state.project&&!state.suite&&!filterKeys.some(k=>k!=='project'&&state[k])&&taskProjectIds([s.id]).includes(state.project)))&&(!state.project||taskProjectIds([s.id]).includes(state.project)));
    const taskIds=s=>db.evaluation_tasks.filter(r=>r.evaluation_id===s.id).map(r=>r.task_id),count=s=>taskIds(s).filter(id=>matchedIds.has(id)).length;
    const value=(s,key)=>key==='count'?String(count(s)):key==='status'?s.status:s.name;
    const visible=pageSlice(sorted(items,value));
    $('result-count').textContent=`${items.length} collections · ${matching.length} matching task/panel records`;
    $('results').innerHTML=visible.length?'<div class="table-wrap"><table class="compact-table collections-table"><thead><tr>'+column('Collection','name')+column('Matching / catalogued tasks','count')+'<th scope="col">Data / code</th>'+column('Evidence','status')+'</tr></thead><tbody>'+visible.map(s=>`<tr><td><button type="button" class="collection-toggle" data-expand-suite="${esc(s.id)}" aria-expanded="${state.open===s.id}" aria-controls="collection-detail-${esc(s.id)}">${esc(s.name)}</button></td><td>${count(s)} / ${taskIds(s).length}</td><td>${resourceLinks(collectionResources[s.id]??[])}</td><td>${esc(statusNames[s.status]??s.status)}</td></tr><tr id="collection-detail-${esc(s.id)}" ${state.open===s.id?'':'hidden'}><td colspan="4" class="task-detail-cell">${state.open===s.id?renderSuite(s,matching):''}</td></tr>`).join('')+'</tbody></table></div>':'<p class="empty">No matching collections.</p>';
  }
  function fact(label,value,citation=""){return value===null||value===undefined||value===""?"":`<dt>${esc(label)}</dt><dd>${esc(value)}${citation}</dd>`;}
  function renderTaskDetail(t){
    const ps=protocols[t.id]??[],vs=variants[t.id]??[],ns=counts[t.id]??[],us=uses[t.id]??[];
    const o=t._output;
    let html=`<p>${esc(t.description)}${cite(t.evidence_id)}</p><dl class="facts">${fact("Dataset",t.dataset_name,fieldEvidence(t.id,"dataset_name",t.evidence_id))}${fact("Target",t.target,fieldEvidence(t.id,"target",t.evidence_id))}${fact("Input",t.input_description,fieldEvidence(t.id,"input_description",t.evidence_id))}${fact("Output",t.output_description,fieldEvidence(t.id,"output_description",o.evidence_id))}${fact("Label basis",t.label_basis,fieldEvidence(t.id,"label_basis",t.evidence_id))}</dl>`;
    html+=resourceDetails(taskResources[t.id]??[])+reviewDetails('tasks',t.id)+splitsExplorer.taskLinks(t.id);
    if(trackCounts[t.id])html+=`<p class="track-summary"><strong>${Number(trackCounts[t.id]).toLocaleString()} source track identities.</strong> The protocols below describe the evaluated subsets and their counts.</p>`;
    html+=`<h4>Output and scoring scope</h4><dl class="facts">${fact('Output type',t._outputLabel,cite(o.evidence_id))}${fact('Prediction form',o.prediction_form)}${fact('Scoring unit',o.scoring_unit,fieldEvidence(o.id,'scoring_unit',o.evidence_id))}${fact('Structure scope',o.structure_scope.replaceAll('-',' '))}${fact('Output definition',o.status==='supported'?'Supported by cited evidence':'Source lacks target/cohort details; see scope below')}</dl><p>${esc(o.rationale)}${cite(o.evidence_id)}</p><p class="muted">${esc(o.limitations)}</p>`;
    for(const f of featureScopes[t.id]||[])html+=`<p class="feature-scope"><strong>${esc(categories[f.feature_id].name)} scope: ${esc(f.scope.replaceAll('-',' '))}.</strong> ${esc(f.rationale)}${cite(f.evidence_id)}</p>`;
    html+='<p>Collections: '+(memberships[t.id]||[]).map(m=>`<a href="#view=evaluations&amp;mode=collections&amp;suite=${encodeURIComponent(m.evaluation_id)}">${esc(suites[m.evaluation_id].name)}</a>${cite(m.evidence_id)}`).join('; ')+'</p>';
    if(t._projects.length)html+='<p>Benchmark project: '+t._projects.map(id=>`<a href="#view=sources&sourceView=projects&amp;project=${encodeURIComponent(id)}">${esc(projects[id].name)}</a>`).join('; ')+'</p>';
    if(t.limitations)html+=`<p class="note">${esc(t.limitations)}${cite(t.evidence_id)}</p>`;
    html+='<h4>Classification</h4><dl class="facts"><dt>Training data</dt><dd>'+t._training.map(f=>esc(f.stageLabel+' / '+f.label)).join('; ')+'. Assignments below are protocol-specific curriculum choices; earlier-stage evaluations remain monitored later.</dd>';
    for(const dim of ["application","capability","region"]){const rs=(taskCategories[t.id]??[]).filter(r=>categories[r.category_id].dimension===dim&&t._cats.includes(r.category_id));if(!rs.length)continue;html+=`<dt>${{application:"Application",capability:"Model capability",region:"Source feature",output:"Output type"}[dim]}</dt><dd>${rs.map(r=>`${esc(categories[r.category_id].name)} <span class="muted">(${esc(r.relation)}; editorial mapping)</span>${cite(r.evidence_id)}`).join("<br>")}</dd>`;}
    const pcs=ps.flatMap(p=>protocolCategories[p.id]??[]);
    if(pcs.length)html+='<dt>Protocol-specific feature</dt><dd>'+[...new Set(pcs.map(r=>r.category_id))].map(id=>esc(categories[id].name)).join('; ')+'. Applies only to the protocol and organism assignments cited below.'+citations(pcs.map(r=>r.evidence_id))+'</dd>';
    html+='<dt>Organism / context</dt><dd>'+((taskPops[t.id]??[]).map(p=>`${esc(populations[p.population_id].name)} — ${esc(p.relation)}. ${esc(p.coverage)}${cite(p.evidence_id)}`).join("<br>")||"The cited source does not provide an organism assignment for this cohort. Coverage placement and source limits below identify the available context.")+'</dd></dl>';
    if(ps.length)html+='<h4>Evaluation protocols</h4>'+ps.map(p=>renderProtocol(p)).join("");else html+='<p class="note">The cited source does not define an executable evaluation protocol. See the source limits for the reported claim.</p>';
    if(ns.length){html+='<h4>Scale and released-file counts</h4><p class="muted">Reported totals, artifact rows and final scored examples may differ. Counts below are not additive; variants and filtering qualifiers matter.</p><div class="table-wrap"><table><thead><tr><th>Partition / variant</th><th>Count</th><th>Unit</th><th>Basis and qualification</th></tr></thead><tbody>'+ns.map(n=>`<tr><td>${esc(n.split)}${n.variant_id?'<br><span class="muted">'+esc(vs.find(v=>v.id===n.variant_id)?.name??n.variant_id)+'</span>':""}${n.protocol_id?'<br><span class="muted">'+esc(ps.find(p=>p.id===n.protocol_id)?.name??n.protocol_id)+'</span>':""}</td><td class="count-number">${Number(n.value).toLocaleString()}</td><td>${esc(n.unit)}</td><td>${esc(n.method)}. ${esc(n.qualifier)}${fieldEvidence(n.id,"value",n.evidence_id)}</td></tr>`).join("")+'</tbody></table></div>';}
    if(vs.length)html+='<details><summary>'+vs.length+' linked dataset / target / condition variants</summary><div class="table-wrap"><table><thead><tr><th>Variant</th><th>Context / input</th><th>Revision / notes</th></tr></thead><tbody>'+vs.map(v=>`<tr><td>${esc(v.name)}${cite(v.evidence_id)}</td><td>${esc(v.context)}${v.input_length?'<br>'+esc(v.input_length):""}${v.target_count?'<br>'+v.target_count+' '+esc(v.target_unit):""}</td><td>${v.dataset_revision?'<code>'+esc(v.dataset_revision)+'</code><br>':""}${esc(v.notes)}</td></tr>`).join("")+'</tbody></table></div></details>';
    html+='<h4>Documented model usage</h4>'+(us.length?'<div class="table-wrap"><table><thead><tr><th>Model</th><th>Attribution</th><th>Source / protocol</th></tr></thead><tbody>'+us.map(u=>`<tr><td>${esc(models[u.model_id].name)}</td><td>${esc(u.provenance.replaceAll("-"," "))}</td><td>${esc(papers[u.paper_id]?.title)}${cite(u.evidence_id)}${u.protocol_id?'<br>'+esc(ps.find(p=>p.id===u.protocol_id)?.name??u.protocol_id):""}${u.note?'<br><span class="muted">'+esc(u.note)+'</span>':""}</td></tr>`).join("")+'</tbody></table></div>':'<p class="muted">This dataset definition is not linked to a task-specific model run by the cited sources. Collection-level participation, where reported, is listed separately.</p>');
    if(t._collectionUses.length)html+='<p class="muted">Collection-level model participation: '+t._collectionUses.map(u=>esc(models[u.model_id].name)+' in '+esc(suites[u.evaluation_id].name)+cite(u.evidence_id)).join('; ')+'. The source does not supply execution for every assay and protocol arm; these are not task-specific usage claims.</p>';
    const fs=db.findings.filter(f=>f.task_id===t.id);if(fs.length)html+='<h4>Audit findings</h4>'+fs.map(f=>`<p class="finding note">${esc(f.description)}${cite(f.evidence_id)}</p>`).join("");
    const mapping=coverageByTask[t.id].mappings;
    html+='<details class="coverage-mapping-evidence"><summary>Coverage placement and evidence</summary><p>Organism labels identify the source of DNA or target proteins, not merely the experimental host. Organism and feature labels do not guarantee separately released data or results for that combination.</p><ul>'+mapping.map(m=>`<li><strong>${esc(m.name)}</strong> · ${esc(m.basis)}. ${esc(m.note||'')}${cite(m.evidence)}${citations(m.supporting)}</li>`).join('')+'</ul></details>';
    const ids=new Set([t.evidence_id,o.evidence_id,...pcs.map(c=>c.evidence_id),...(fields[o.id]??[]).map(f=>f.evidence_id),...ps.map(p=>p.source_evidence_id),...ns.map(n=>n.evidence_id),...vs.map(v=>v.evidence_id),...us.map(u=>u.evidence_id),...fs.map(f=>f.evidence_id),...(fields[t.id]??[]).map(f=>f.evidence_id),...mapping.flatMap(m=>[m.evidence,...m.supporting])]);
    html+=renderReferences([...ids]);
    html+=`<p class="muted">Record: <code>${esc(t.id)}</code> · <a href="#view=evaluations&amp;task=${encodeURIComponent(t.id)}">Permanent task link</a></p>`;
    return html;
  }
  function renderProtocol(p){
    const assignments=(protocolCategories[p.id]??[]).map(c=>`<p class="protocol-feature"><strong>${esc(categories[c.category_id].name)}</strong>${c.population_id?' · '+esc(populations[c.population_id].name):''}: ${esc(c.rationale)}${cite(c.evidence_id)}</p>`).join('')+(protocolTraining[p.id]??[]).map(a=>{const f=trainingColumns[a.component_id];return `<p class="protocol-training"><strong>${esc(f.stageLabel+' / '+f.group+' / '+f.label)}</strong>${a.population_id?' · '+esc(populations[a.population_id].name):''}. ${esc(a.rationale)}${cite(a.evidence_id)}</p>`;}).join('');
    const ms=(metricLinks[p.id]??[]).map(m=>metrics[m.metric_id].name+(m.is_primary?" (primary)":"")+" — "+m.aggregation).join("; ");
    const field=(name,label,value)=>{
      const r=(protocolReviews[p.id]??[]).find(r=>r.field===name);
      return r?fact(label,r.detail,citations([r.evidence_id,...(fields[p.id]??[]).filter(f=>f.field===name).map(f=>f.evidence_id)])):fact(label,value,fieldEvidence(p.id,name,p.source_evidence_id));
    };
    return `<article class="protocol"><h4>${esc(p.name)}${cite(p.source_evidence_id)}</h4>${assignments}<dl class="facts">${fact("Adaptation",p.adaptation)}${fact("Model interface",p.model_interface,fieldEvidence(p.id,"model_interface",p.source_evidence_id))}${field("requires_embeddings","Embeddings",p.requires_embeddings?"Required":"No separate embedding export required")}${field("fitted_component","Fitted component",p.fitted_component)}${fact("Partition rule",p.split_rule,fieldEvidence(p.id,"split_rule",p.source_evidence_id))}${fact("Split unit",p.split_unit)}${field("selection","Selection",p.selection)}${fact("Metrics",ms||"The cited source does not specify a metric",fieldEvidence(p.id,"metrics",p.source_evidence_id))}</dl>${p.notes?'<p>'+esc(p.notes)+fieldEvidence(p.id,'notes',p.source_evidence_id)+'</p>':""}</article>`;
  }

  function renderReferences(ids){return `<details class="references"><summary>Evidence and source locators (${ids.length})</summary><ol>${ids.map(id=>{const e=evidence[id];if(!e)return"";const s=sources[e.source_id];return `<li value="${e.number}"><a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(s.title)}</a> · ${esc(e.basis)}<br>${esc(e.locator)}. ${esc(e.statement)}<br><span class="muted">${esc(s.version??"")} · inspected ${esc(e.inspected)}${s.sha256?' · SHA-256 <code>'+esc(s.sha256)+'</code>':""}</span></li>`;}).join("")}</ol></details>`;}
  function renderSuite(s,matched){
    const links=db.evaluation_tasks.filter(r=>r.evaluation_id===s.id),all=links.map(r=>tasks[r.task_id]),subset=all.filter(t=>matched.some(m=>m.id===t.id));
    const classes=dim=>[...new Set(all.flatMap(t=>categoryNames(t,dim)))].sort();
    const pops=[...new Set(all.flatMap(t=>(taskPops[t.id]??[]).map(p=>populations[p.population_id].name)))].sort();
    const ps=taskProjectIds([s.id]);
    const participants=(collectionUses[s.id]??[]);
    const participation=participants.length?'<p>Collection participants: '+participants.map(u=>esc(models[u.model_id].name)+cite(u.evidence_id)).join('; ')+'. The source does not identify every task and protocol these models ran; documented runs appear in task details.</p>':'';
    const projectLinks=ps.length?'<p>Project: '+ps.map(id=>`<a href="#view=sources&sourceView=projects&amp;project=${encodeURIComponent(id)}">${esc(projects[id].name)}</a>`).join('; ')+'</p>':'';
    return `<article class="collection"><h3>${esc(s.name)} ${tags([statusNames[s.status]??s.status])}</h3><p>${esc(s.description)}${cite(s.evidence_id)}</p>${participation}${projectLinks}${resourceDetails(collectionResources[s.id]??[])}${reviewDetails('evaluations',s.id)}<p class="muted">${links.length} linked task/panel records · ${subset.length} match current filters.</p><dl class="facts">${fact("Applications",classes("application").join("; "))}${fact("Capabilities",classes("capability").join("; "))}${fact("Output types",classes("output").join("; "))}${fact("Genomic features",classes("region").join("; "))}${fact("Organisms / contexts",pops.join("; "))}</dl><p>${esc(s.scope_note)}</p>${s.notes?'<p class="note">'+esc(s.notes)+fieldEvidence(s.id,'output_audit',s.evidence_id)+'</p>':""}<p><button data-suite="${esc(s.id)}" type="button" class="secondary">View tasks</button></p><details><summary>Constituent tasks and source-specific notes</summary><ul>${links.map(r=>`<li><a href="#view=evaluations&amp;task=${encodeURIComponent(r.task_id)}">${esc(tasks[r.task_id].name)}</a>${r.note?' — '+esc(r.note):""}${cite(r.evidence_id)}</li>`).join("")}</ul></details><p class="muted">These labels describe the collection as a whole, not every task.</p></article>`;
  }
  function paperLink(id){const p=papers[id];return `<a href="${esc(sources[p.source_id].url)}">${esc(p.title)}</a>`;}
  function renderProjectReviews(){
    const names={"adoption-not-established":"Independent adoption not documented","outside-definition":"Outside project definition"};
    return '<details class="project-reviews"><summary>Other sources reviewed for project inclusion</summary><p class="muted">These are source-review decisions, not additional projects. Failure to establish adoption in this review is not proof that a resource has no users. Papers and useful tasks remain in scope.</p><div class="table-wrap"><table><thead><tr><th>Source</th><th>Decision</th><th>Reason and evidence</th></tr></thead><tbody>'+db.project_reviews.filter(r=>r.decision!=="qualified").sort((a,b)=>a.name.localeCompare(b.name)).map(r=>`<tr><td>${esc(r.name)}</td><td>${esc(names[r.decision])}</td><td>${esc(r.rationale)}${cite(r.evidence_id)}</td></tr>`).join('')+'</tbody></table></div></details>';
  }
  function projectParts(p){
    const links=db.project_review_evaluations.filter(l=>l.review_id===p.review_id);
    return {links,uses:db.project_adoptions.filter(a=>a.review_id===p.review_id),
      papers:db.project_review_papers.filter(l=>l.review_id===p.review_id&&l.relation!=="adoption-evidence"),
      resources:[...new Map(links.flatMap(l=>collectionResources[l.evaluation_id]??[]).map(l=>[l.resource_id+'|'+l.relation,l])).values()]};
  }
  function projectDetail(p){
    const r=reviews[p.review_id],parts=projectParts(p);
    const ids=[...new Set([p.evidence_id,r.evidence_id,...parts.uses.map(a=>a.evidence_id),...parts.papers.map(l=>l.evidence_id),...parts.links.map(l=>l.evidence_id),...db.field_evidence.filter(f=>f.entity_table==='project_summaries'&&f.entity_id===p.id).map(f=>f.evidence_id)])];
    return `<div class="record-detail project-detail"><h3>${esc(p.name)}</h3><p>${esc(p.description)}${cite(p.evidence_id)}</p><h4>Papers and releases</h4><p>${parts.papers.map(l=>paperLink(l.paper_id)+' ('+esc(l.relation.replaceAll('-',' '))+')'+cite(l.evidence_id)).join('<br>')||'The cited project documentation is the introducing source.'}</p><ul>${parts.links.map(l=>`<li><a href="#view=evaluations&mode=collections&suite=${encodeURIComponent(l.evaluation_id)}">${esc(suites[l.evaluation_id].name)}</a> — ${esc(l.note)}${cite(l.evidence_id)}</li>`).join('')}</ul>${resourceDetails(parts.resources)}<h4>Independent use and inclusion evidence</h4><p>${esc(r.rationale)}${cite(r.evidence_id)}</p><div class="table-wrap"><table class="project-adoption-table"><thead><tr><th>Adopter / source</th><th>Use and independence</th><th>Release, subset and limitations</th></tr></thead><tbody>${parts.uses.map(a=>`<tr><td>${esc(a.adopter_group)}${a.paper_id?'<br>'+paperLink(a.paper_id):''}</td><td>${esc(a.kind.replaceAll('-',' '))} · ${esc(a.independence.replaceAll('-',' '))}<small>${esc(a.independence_note)}</small></td><td>${esc(a.scope)}${cite(a.evidence_id)}</td></tr>`).join('')}</tbody></table></div><p class="muted">Reviewed ${esc(r.reviewed)}. ${esc(r.search_scope)}</p>${renderReferences(ids)}</div>`;
  }
  function renderProjects(){
    const policy=db.metadata.find(r=>r.key==="project_policy")?.value;
    const rows=[...db.project_summary].sort((a,b)=>a.name.localeCompare(b.name)),summaries=index(db.project_summaries);
    const summaryCell=(id,field)=>esc(summaries[id][field])+citations(db.field_evidence.filter(r=>r.entity_table==='project_summaries'&&r.entity_id===id&&r.field===field).map(r=>r.evidence_id));
    $('other-view').innerHTML=`<p class="catalogue-table-note">${rows.length} projects. Select a project for papers, releases and adoption evidence. Counts are catalogued dataset–target tasks; external use often covers only a subset of a project.</p><div class="table-wrap catalogue-table-wrap"><table class="catalogue-table project-table"><thead><tr><th>Project</th><th>Biological coverage</th><th>Evaluation methods</th><th>Documented independent use</th><th>Collections / resources</th></tr></thead><tbody>${rows.map(p=>{const parts=projectParts(p);return `<tr class="catalogue-row ${state.project===p.id?'selected':''}" data-project-id="${esc(p.id)}"><td><a class="record-toggle" href="#view=sources&sourceView=projects&project=${encodeURIComponent(p.id)}" data-project-open="${esc(p.id)}" aria-expanded="${state.project===p.id}" aria-controls="project-detail-${esc(p.id)}">${esc(p.name)}</a><small>${p.task_count} catalogued tasks<br>${p.independent_groups} independent adopter groups</small></td><td>${summaryCell(p.id,'coverage')}</td><td>${summaryCell(p.id,'procedures')}</td><td><ul class="project-use-list">${parts.uses.filter(a=>a.independence==='independent'&&a.kind!=='citation-only').map(a=>`<li>${esc(a.summary)}${cite(a.evidence_id)}</li>`).join('')}</ul></td><td>${parts.links.map(l=>`<a class="project-collection-link" href="#view=evaluations&mode=collections&suite=${encodeURIComponent(l.evaluation_id)}">${esc(suites[l.evaluation_id].name)}</a>`).join('')}${resourceLinks(parts.resources)}</td></tr>${state.project===p.id?`<tr class="catalogue-expanded" id="project-detail-${esc(p.id)}"><td colspan="5">${projectDetail(p)}</td></tr>`:''}`;}).join('')}</tbody></table></div>${state.project&&!projects[state.project]?'<p class="empty">Project not found.</p>':''}<details class="project-policy"><summary>Project inclusion criteria</summary><p>${esc(policy)}${cite('project-policy')}</p></details>${renderProjectReviews()}`;
    for(const el of $('other-view').querySelectorAll('[data-project-open]'))el.addEventListener('click',e=>{e.preventDefault();const id=el.dataset.projectOpen;setState({...state,project:state.project===id?'':id});$('other-view').querySelector(`[data-project-open="${CSS.escape(id)}"]`)?.focus({preventScroll:true});});
    if(state.project)$('other-view').querySelector(`[data-project-id="${CSS.escape(state.project)}"]`)?.scrollIntoView({block:'nearest'});
  }
  function modelDetail(m){
    const assoc=db.model_evaluations.filter(u=>u.model_id===m.id),original=[...new Set(assoc.filter(u=>["original-paper","original-release"].includes(u.provenance)).map(u=>u.task_id))],external=[...new Set(assoc.filter(u=>u.provenance==="external-evaluation").map(u=>u.task_id))];
    const properties=db.model_properties.filter(p=>p.model_id===m.id);
    const sharedNotes=[...new Set(properties.map(p=>p.notes).filter(note=>note&&properties.filter(p=>p.notes===note).length>1))];
    const aggregate=db.model_collection_evaluations.filter(u=>u.model_id===m.id);
    const aggregateHtml=aggregate.length?'<h4>Collection-level participation</h4><ul>'+aggregate.map(u=>`<li><a href="#view=evaluations&amp;mode=collections&amp;suite=${encodeURIComponent(u.evaluation_id)}">${esc(suites[u.evaluation_id].name)}</a> — ${esc(u.scope)}${cite(u.evidence_id)}</li>`).join("")+'</ul>':"";
    const propertyTable=properties.length?'<details class="model-properties" open><summary>Corpus, architecture and evaluation procedures</summary><div class="table-wrap"><table><thead><tr><th>Property</th><th>Evidence and limitations</th></tr></thead><tbody>'+properties.map(p=>`<tr><td>${esc(p.name)}<br><span class="muted">${esc(p.category)} · ${esc(p.status)}${p.variant?' · '+esc(p.variant):''}</span></td><td>${esc(p.value)}${citations([p.evidence_id,...(fields[p.id]??[]).map(f=>f.evidence_id)])}${p.notes&&!sharedNotes.includes(p.notes)?'<p class="muted">'+esc(p.notes)+'</p>':''}</td></tr>`).join('')+'</tbody></table></div>'+sharedNotes.map(note=>'<p class="muted">'+esc(note)+'</p>').join('')+'</details>':'';
    return `<div class="record-detail model-detail"><h3>${esc(m.name)}</h3><p>${esc(m.description)}${cite(m.evidence_id)}</p>${m.notes?'<p class="note">'+esc(m.notes)+citations((fields[m.id]??[]).filter(f=>f.entity_table==='models').map(f=>f.evidence_id))+'</p>':""}<p><a href="${esc(sources[papers[m.paper_id].source_id].url)}">${esc(papers[m.paper_id].title)}</a></p>${propertyTable}${aggregateHtml}${reviewDetails('models',m.id)}<p class="muted">${original.length} documented original-source task/panel associations · ${external.length} external-evaluation associations. Associations refer to the cited releases.</p><details><summary>Task associations by provenance</summary><ul>${[...new Set(assoc.map(u=>u.task_id))].map(id=>`<li><a href="#view=evaluations&amp;task=${encodeURIComponent(id)}">${esc(tasks[id].name)}</a> — ${esc([...new Set(assoc.filter(u=>u.task_id===id).map(u=>u.provenance))].join("; "))}</li>`).join("")||'<li>The cited source does not supply task-specific model runs.</li>'}</ul></details></div>`;
  }

  function renderModels(){
    const summaries=index(db.model_summaries);
    const rows=[...db.models].sort((a,b)=>a.scope.localeCompare(b.scope)*-1||a.name.localeCompare(b.name));
    const href=id=>'#view=sources&sourceView=models&model='+encodeURIComponent(id);
    const summaryCell=(id,field)=>esc(summaries[id][field])+citations(db.field_evidence.filter(r=>r.entity_table==='model_summaries'&&r.entity_id===id&&r.field===field).map(r=>r.evidence_id));
    $('other-view').innerHTML=`<p class="catalogue-table-note">${rows.length} models. Select a model for source notes, detailed properties and evaluation associations. Context lengths refer to training unless inference, adaptation or output is specified.</p><div class="table-wrap catalogue-table-wrap"><table class="catalogue-table model-table"><thead><tr><th>Model</th><th>Architecture / encoding</th><th>Training data</th><th>Context</th><th>Paper / report</th></tr></thead><tbody>${rows.map(m=>`<tr class="catalogue-row ${state.model===m.id?'selected':''}" data-model-id="${esc(m.id)}"><td><a class="record-toggle" href="${href(m.id)}" data-model-open="${esc(m.id)}" aria-expanded="${state.model===m.id}" aria-controls="model-detail-${esc(m.id)}">${esc(m.name)}</a><small>${m.scope==='primary'?'Primary model':'Evaluation source'}</small></td><td>${summaryCell(m.id,'architecture')}<small>${summaryCell(m.id,'tokenization')}</small></td><td>${summaryCell(m.id,'training_data')}</td><td>${summaryCell(m.id,'context')}</td><td><a href="${esc(sources[papers[m.paper_id].source_id].url)}" title="${esc(papers[m.paper_id].title)}">${papers[m.paper_id].year} · ${esc(papers[m.paper_id].status)}</a><small><a href="#view=sources&sourceView=papers&paper=${encodeURIComponent(m.paper_id)}">Source details</a></small></td></tr>${state.model===m.id?`<tr class="catalogue-expanded" id="model-detail-${esc(m.id)}"><td colspan="5">${modelDetail(m)}</td></tr>`:''}`).join('')}</tbody></table></div>`;
    rows.forEach((m,i)=>{
      if(m.scope!==rows[i-1]?.scope)$('other-view').querySelector(`[data-model-id="${CSS.escape(m.id)}"]`).dataset.outline=m.scope==='primary'?'Primary models':'Evaluation sources';
    });
    for(const el of $('other-view').querySelectorAll('[data-model-open]'))el.addEventListener('click',e=>{e.preventDefault();const id=el.dataset.modelOpen;setState({...state,model:state.model===id?'':id});$('other-view').querySelector(`[data-model-open="${CSS.escape(id)}"]`)?.focus({preventScroll:true});});
    if(state.model)$('other-view').querySelector(`[data-model-id="${CSS.escape(state.model)}"]`)?.scrollIntoView({block:'nearest'});
  }
  function paperDetail(p){
    const s=sources[p.source_id];
    const projectLinks=db.project_review_papers.filter(l=>l.paper_id===p.id&&projectsByReview[l.review_id]);
    return `<div class="record-detail paper-detail"><h3>${paperLink(p.id)}</h3><p>${esc(s.version??'')}${p.publication_date?' · '+esc(p.publication_date):''}${p.doi?' · DOI '+esc(p.doi):''}</p>${p.notes?`<p>${esc(p.notes)}${fieldEvidence(p.id,'notes',p.source_evidence_id)}</p>`:''}${projectLinks.length?`<p>Benchmark projects: ${projectLinks.map(l=>`<a href="#view=sources&sourceView=projects&project=${encodeURIComponent(projectsByReview[l.review_id].id)}">${esc(projectsByReview[l.review_id].name)}</a> (${esc(l.relation)})`).join(' · ')}</p>`:''}${reviewDetails('papers',p.id)}<details class="paper-metadata"><summary>Inspected source</summary><p>${esc(s.kind)} · retrieved ${esc(s.retrieved)} · ${esc(s.availability)}</p>${s.sha256?`<p>SHA-256: <code>${esc(s.sha256)}</code></p>`:''}${s.notes?`<p>${esc(s.notes)}</p>`:''}</details></div>`;
  }
  function renderPapers(){
    const rows=[...db.papers].sort((a,b)=>(b.year-a.year)||a.title.localeCompare(b.title));
    const href=id=>'#view=sources&sourceView=papers&paper='+encodeURIComponent(id);
    const related=p=>{
      const ms=db.models.filter(m=>m.paper_id===p.id),es=db.evaluations.filter(e=>e.paper_id===p.id);
      const ps=[...new Set(db.project_review_papers.filter(l=>l.paper_id===p.id&&projectsByReview[l.review_id]).map(l=>projectsByReview[l.review_id].id))];
      const items=[...ms.map(m=>`<a href="#view=sources&sourceView=models&model=${encodeURIComponent(m.id)}">${esc(m.name)}</a>`),...es.filter(e=>!ms.length).map(e=>`<a href="#view=evaluations&mode=collections&suite=${encodeURIComponent(e.id)}">${esc(e.name)}</a>`),...ps.map(id=>`<a href="#view=sources&sourceView=projects&project=${encodeURIComponent(id)}">${esc(projects[id].name)}</a>`)];
      return [...new Set(items)].join(' · ')||esc(p.scope.replaceAll('-',' '));
    };
    const representation=s=>s.availability!=='available'?'Abstract / metadata':({'paper':'Full text','documentation':'Official documentation','technical-web-report':'Technical web report','leaderboard':'Leaderboard'}[s.kind]||s.kind);
    $('other-view').innerHTML=`<p class="catalogue-table-note">${rows.length} papers and reports. Titles link to primary sources; Details shows the inspected version, source notes and associated projects.</p><div class="table-wrap catalogue-table-wrap"><table class="catalogue-table paper-table"><thead><tr><th>Year</th><th>Paper / report</th><th>Models / collections / projects</th><th>Inspected source</th><th>Details</th></tr></thead><tbody>${rows.map(p=>{const s=sources[p.source_id];return `<tr class="catalogue-row ${state.paper===p.id?'selected':''}" data-paper-id="${esc(p.id)}"><td>${esc(p.year)}</td><td>${paperLink(p.id)}<small>${esc(p.status)} · ${esc(p.scope.replaceAll('-',' '))}</small></td><td>${related(p)}</td><td>${esc(representation(s))}</td><td><a class="record-toggle" href="${href(p.id)}" data-paper-open="${esc(p.id)}" aria-expanded="${state.paper===p.id}" aria-controls="paper-detail-${esc(p.id)}" aria-label="Details for ${esc(p.title)}">Details</a></td></tr>${state.paper===p.id?`<tr class="catalogue-expanded" id="paper-detail-${esc(p.id)}"><td colspan="5">${paperDetail(p)}</td></tr>`:''}`;}).join('')}</tbody></table></div>`;
    rows.forEach((p,i)=>{
      if(p.year!==rows[i-1]?.year)$('other-view').querySelector(`[data-paper-id="${CSS.escape(p.id)}"]`).dataset.outline=String(p.year);
    });
    for(const el of $('other-view').querySelectorAll('[data-paper-open]'))el.addEventListener('click',e=>{e.preventDefault();const id=el.dataset.paperOpen;setState({...state,paper:state.paper===id?'':id});$('other-view').querySelector(`[data-paper-open="${CSS.escape(id)}"]`)?.focus({preventScroll:true});});
    if(state.paper)$('other-view').querySelector(`[data-paper-id="${CSS.escape(state.paper)}"]`)?.scrollIntoView({block:'nearest'});
  }
  function renderOther(){
    if(state.view==='data'){renderData($('other-view'),esc);return;}
    if(state.view==='taxonomy'){renderTaxonomy($('other-view'),{db,esc,state});return;}
    if(state.view==='annotations'){renderAnnotations($('other-view'),{db,esc,state});return;}
    if(state.view==="architecture"){
      const id=state.archView==='base'?'base':'classifier';
      const model=$("architecture-page").content.querySelector(`[data-arch="${id}"]`);
      $("other-view").replaceChildren(model.cloneNode(true));
      for(const copy of $("other-view").querySelectorAll('.copy-code'))copy.addEventListener('click',async()=>{
        const code=copy.closest('.head-code').querySelector('pre code');
        try {
          await navigator.clipboard.writeText(code.textContent);
          copy.textContent='Copied';
        } catch {
          window.getSelection().selectAllChildren(code);
          copy.textContent='Selected · copy manually';
        }
        setTimeout(()=>{copy.textContent='Copy code';},2200);
      });
      return;
    }
    if(state.view==='evaluations'){derivedEvaluations.render(state);return;}
    if(state.view==='plan'){
      const article=trainingPlan.firstElementChild.cloneNode(true);
      // The page header displays the document's leading title.
      article.querySelector(":scope > h1:first-child")?.remove();
      $("other-view").replaceChildren(article);
      return;
    }
    if(state.view==="reports"){
      const report=reports.find(r=>r.id===state.report);
      if(state.report==="splits"){
        splitsExplorer.render(state);
      }else if(state.report==="functional-genomic-elements"){
        renderFunctionalElements($("other-view"));
      }else if(report?.matrix){
        const frame=document.createElement('iframe');
        frame.className='report-matrix';
        frame.title='Evo evaluation coverage matrix';
        frame.src=report.matrix;
        $('other-view').replaceChildren(frame);
      }else{
        renderReportIndex($('other-view'),esc);
      }
      return;
    }
    if(state.view==='sources'){
      ({projects:renderProjects,models:renderModels,papers:renderPapers,providers:()=>renderProviders($('other-view'),esc)})[state.sourceView]();
      const title={projects:'Projects',models:'Models',papers:'Papers',providers:'Annotations'}[state.sourceView];
      $('other-view').insertAdjacentHTML('afterbegin',`<h2 class="subview-heading">${title}</h2>`);return;
    }

  }
  $("export").addEventListener("click",()=>{
    const quote=s=>'"'+String(s??"").replaceAll('"','""')+'"';
    const rows=[["id","task","dataset","target","type","evidence_level","collections","projects","applications","organisms","assay_or_sample_hosts","capabilities","genomic_features","scored_output","prediction_form","scoring_unit","output_review_status","structure_scope","evo2_original","evo2_external","data_resources","source_limits","source_review_date","source"]];
    for(const t of matching)rows.push([t.id,t.name,t.dataset_name,t.target,t.task_type,t.status,t._suites.map(k=>suites[k].name).join("; "),t._projects.map(k=>projects[k].name).join("; "),categoryNames(t,"application").join("; "),originNames(t).join('; '),(taskPops[t.id]??[]).filter(p=>['assay-host','sample-host'].includes(p.relation)).map(p=>populations[p.population_id].name+' ('+p.relation+')').join('; '),categoryNames(t,"capability").join("; "),categoryNames(t,"region").join("; "),t._outputLabel,t._output.prediction_form,t._output.scoring_unit,t._output.status,t._output.structure_scope,t._original?"listed in original-paper inventory":"not listed in original-paper inventory",t._external?"task-specific use documented":t._collectionUses.some(u=>u.model_id==="evo2")?"collection participant; assay execution not specified":"no task-specific association in cited sources",(taskResources[t.id]??[]).map(l=>resources[l.resource_id].url).join("; "),(sourceLimits[t.id]??[]).filter(l=>l.entity_table==='tasks').map(l=>l.field+": "+l.reason+" — "+l.detail).join("; "),(sourceReviews[t.id]??[]).find(r=>r.entity_table==='tasks')?.reviewed??"",evidence[t.evidence_id].url]);
    const url=URL.createObjectURL(new Blob([rows.map(r=>r.map(quote).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="marin-glm-tasks.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  readState();
})();
