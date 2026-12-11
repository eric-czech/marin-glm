# Taxonomy

The project uses **Domain → Division → Branch → Taxon → Species**. Each species has one taxon, and every grouping has one parent at the preceding level. Domains are Eukaryotes, Bacteria, Archaea and Viruses. Eukaryotes contains the Animals, Plants, Fungi and Protists divisions. The other domains each have a single, same-named division.

Project levels reflect useful groupings for comparing coverage. They can cut across NCBI ranks. Plants follows NCBI Viridiplantae and includes green algae. Protists covers the remaining eukaryotes, including red algae and glaucophytes. Viruses has a top-level domain in the project.

## Identities and joins

The [database](data.md) stores stable IDs and direct parent links in `domains`, `divisions`, `branches`, `taxa` and `species`. The [taxonomy export](../data/support/site/project-taxonomy.json) uses the same links. The [site population](../data/support/site/project-species.tsv.gz) lists each species’ NCBI TaxID, project taxon, name, TimeTree match and coverage.

For example, count species with a measured T1 or T2 CDS window in each Monocot taxon.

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

## NCBI mapping

The species registry uses resolved NCBI TaxIDs. `detail_ncbi_taxon_rules` maps NCBI lineages to project taxa using included subtrees and recorded exceptions. `detail_ncbi_taxa` names the NCBI boundaries. For example, the Ungulates taxon covers even- and odd-toed ungulates with Cetacea assigned to its own taxon. TimeTree supplies evolutionary distances independently of the project hierarchy.

## Presentation

The [tree](https://eric-czech.github.io/marin-glm/#view=taxonomy) and Annotations have the same species population and filters. Domain colors and Division headings frame Branch labels, Taxon rows and individual species marks. The marks show evaluation selections, reserved relatives and TimeTree mapping status. Open a taxon for its NCBI mapping, species list and annotation coverage. The [matrix layouts](organism-views.md) roll up these same memberships. Data totals use the seven divisions.
