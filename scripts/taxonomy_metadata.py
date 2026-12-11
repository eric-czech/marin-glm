"""Export and verify taxonomy metadata against the canonical species memberships."""

import json


def export(db):
    tags = {
        tag_id: dict(type=kind, label=label, scope=json.loads(scope))
        for tag_id, kind, label, scope in db.execute(
            "SELECT id,type,label,scope FROM taxonomy_tags ORDER BY id"
        )
    }
    nodes = {f"{kind}:{node_id}": dict(tags=[], notes=[]) for kind, node_id in db.execute(
        "SELECT kind,id FROM taxonomy_node_refs ORDER BY kind,id"
    )}
    for kind, node_id, tag in db.execute(
        "SELECT node_kind,node_id,tag_id FROM taxonomy_node_tags ORDER BY node_kind,node_id,tag_id"
    ):
        nodes[f"{kind}:{node_id}"]["tags"].append(tag)
    for kind, node_id, note_type, description, statements in db.execute(
        "SELECT node_kind,node_id,type,description,statements FROM taxonomy_notes ORDER BY node_kind,node_id,type"
    ):
        nodes[f"{kind}:{node_id}"]["notes"].append(
            dict(type=note_type, description=description, statements=json.loads(statements))
        )
    return dict(tags=tags, nodes=nodes)


def refresh_ncbi_members(db, lineage, name):
    """Update the retained NCBI subsets from a local taxonomy snapshot."""
    metadata = export(db)
    scopes = [tag["scope"] for tag in metadata["tags"].values()]
    scopes.extend(statement["scope"] for node in metadata["nodes"].values()
                  for note in node["notes"] for statement in note["statements"])
    roots = {term for scope in scopes for terms in scope.values() for term in terms if type(term) is int}
    members = {root: [] for root in roots}
    for (taxid,) in db.execute("SELECT ncbi_taxid FROM primary_species ORDER BY ncbi_taxid"):
        path = lineage(taxid)
        if not path:
            raise ValueError(f"Local NCBI taxonomy cannot resolve catalog species {taxid}")
        for root in roots.intersection(path):
            members[root].append(taxid)
    for root, species in sorted(members.items()):
        scientific_name = name(root)
        if not scientific_name:
            raise ValueError(f"Local NCBI taxonomy cannot resolve scope {root}")
        db.execute("INSERT OR IGNORE INTO detail_ncbi_taxa VALUES (?,?)", (root, scientific_name))
        db.execute("INSERT OR REPLACE INTO detail_ncbi_scope_members VALUES (?,?)",
                   (root, json.dumps(species, separators=(",", ":"))))


def validate(db, tree, species_taxa):
    metadata = tree["metadata"]
    levels = (("domain", "domains"), ("division", "divisions"), ("branch", "branches"), ("taxon", "taxa"))
    project = {
        f"{kind}:{node_id}": set()
        for kind, registry in levels for node_id in tree[registry]
    }
    for (taxid,) in db.execute("SELECT ncbi_taxid FROM species"):
        project[f"species:{taxid}"] = set()
    for taxid, taxon in species_taxa.items():
        branch = tree["taxa"][taxon]["branch"]
        division = tree["branches"][branch]["division"]
        domain = tree["divisions"][division]["domain"]
        for ref in (f"species:{taxid}", f"taxon:{taxon}", f"branch:{branch}",
                    f"division:{division}", f"domain:{domain}"):
            project[ref].add(taxid)

    ncbi = {
        taxid: set(json.loads(species))
        for taxid, species in db.execute("SELECT ncbi_taxid,species_ids FROM detail_ncbi_scope_members")
    }

    def resolve(term):
        if type(term) is int and term in ncbi:
            return ncbi[term].intersection(species_taxa)
        if isinstance(term, str) and term in project:
            return project[term]
        raise ValueError(f"Unknown taxonomy scope reference: {term!r}")

    def evaluate(scope):
        if not isinstance(scope, dict) or set(scope) - {"include", "exclude"}:
            raise ValueError(f"Invalid taxonomy scope: {scope!r}")
        include, exclude = scope.get("include"), scope.get("exclude", [])
        if not isinstance(include, list) or not include or not isinstance(exclude, list):
            raise ValueError(f"Invalid taxonomy scope: {scope!r}")
        return set().union(*(resolve(term) for term in include)).difference(
            *(resolve(term) for term in exclude)
        )

    for tag_id, tag in metadata["tags"].items():
        scope = tag["scope"]
        members = evaluate(scope)
        if any(type(term) is not int for terms in scope.values() for term in terms):
            raise ValueError(f"Lineage tag requires NCBI TaxIDs: {tag_id}")
        attached = [project[ref] for ref, node in metadata["nodes"].items() if tag_id in node["tags"]]
        if set().union(*attached) != members:
            raise ValueError(f"Tag assignments disagree with lineage scope: {tag_id}")

    for ref, node in metadata["nodes"].items():
        for note in node["notes"]:
            if not note["statements"]:
                raise ValueError(f"Missing taxonomy note scope: {ref}")
            for statement in note["statements"]:
                actual = evaluate(statement["scope"])
                expected = resolve(statement.get("target", ref))
                matches = (actual == expected if statement["relation"] == "equals" else
                           actual <= expected if statement["relation"] == "subset" else False)
                if not matches:
                    raise ValueError(f"Note scope disagrees with taxonomy: {ref}, {statement}")
