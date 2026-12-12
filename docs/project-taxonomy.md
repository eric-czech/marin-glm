# Taxonomy

The project uses **Domain → Division → Branch → Taxon → Species**. Each species has one taxon, and every grouping has one parent at the preceding level. Domains are Eukaryotes, Bacteria, Archaea and Viruses. Eukaryotes contains the Animals, Plants, Fungi and Protists divisions. The other domains each have a single, same-named division.

Project levels reflect useful groupings for comparing coverage. They can cut across NCBI ranks. Plants follows NCBI Viridiplantae and includes green algae. Protists covers the remaining eukaryotes, including red algae and glaucophytes. Viruses has a top-level domain in the project.

## Identities and joins

The [database](data.md) stores stable IDs and direct parent links in `domains`, `divisions`, `branches`, `taxa` and `species`. The [taxonomy export](../data/support/site/project-taxonomy.json) uses the same links. The [site population](../data/support/site/project-species.tsv.gz) lists each species’ NCBI TaxID, project taxon, name, TimeTree match and coverage.

For example, count species with a cataloged T1 or T2 CDS window in each Monocot taxon.

```sql
SELECT t.id, t.label, count(a.ncbi_taxid) AS species_with_windows
FROM taxa t
JOIN primary_species s ON s.taxon_id = t.id
LEFT JOIN annotation_coverage a
  ON a.ncbi_taxid = s.ncbi_taxid AND a.feature_id = 'cds'
 AND a.best_counted_tier <= 2
WHERE t.branch_id = 'monocots'
GROUP BY t.id, t.label
ORDER BY t.sort_order;
```

For counts on the project reference, use the measured feature summaries documented in [Data](data.md#reference-annotations-and-windows).

## NCBI mapping

The species registry uses resolved NCBI TaxIDs. `detail_ncbi_taxon_rules` maps NCBI lineages to project taxa using included subtrees and recorded exceptions. `detail_ncbi_taxa` names the NCBI boundaries. For example, the Ungulates taxon covers even- and odd-toed ungulates with Cetacea assigned to its own taxon. TimeTree supplies evolutionary distances independently of the project hierarchy.

## Tags and scope notes

A tag or note attaches to a typed node reference such as `division:plants`, `branch:other-mammals`, or `taxon:ferns-lycophytes`. Nodes at any level, including domains and species, can carry metadata. The Vertebrates tag includes NCBI TaxID 7742. The Invertebrates tag includes TaxID 33208 and excludes 7742. The Angiosperm tag includes TaxID 3398. A lineage tag applies only to nodes explicitly assigned to it. All species under a tagged node must fall within the tag’s scope. Tags are available in the database and the public taxonomy export.

Notes have a type, plain English text, and structured scope statements. A scope takes the union of its included NCBI subtrees or project nodes and subtracts the union of its exclusions. A statement checks that this set matches or is contained in a specified project node. `label_exception` adds a small mark to the displayed label. `scope_clarification` provides additional scope details.

The build checks these statements and tag assignments against the catalog using the retained NCBI subtree memberships in `detail_ncbi_scope_members`. When a catalog update affects a referenced NCBI subtree, use `python scripts/project.py refresh-taxonomy-scope --ncbi path/to/taxa.sqlite` on the working database with a local NCBI snapshot that resolves the catalog species. Then validate and commit the working database as usual.

## Presentation

The [tree](https://eric-czech.github.io/marin-glm/#view=taxonomy) and Annotations use the same species population and evidence subsets. The tree lists Taxa directly under each Division, with Domain colors and individual species marks. Hover over a Taxon or species to see its path through the Branch. The marks show evaluation selections, reserved relatives and TimeTree mapping status. Open a taxon for its NCBI mapping, species list and annotation coverage. The [matrix layouts](organism-views.md) roll up these same memberships. Data totals use the seven divisions.

The organism matrices mark lineage groups inside the Branch column for Animals and Plants. The five named flowering-plant branches carry the Angiosperm tag. Other plants contains the rest of Viridiplantae. Scope notes open from the row index on hover or keyboard focus.
