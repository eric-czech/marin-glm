# Taxonomy

[Explore the taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy). **Clade** means the fixed level immediately above species. Every species belongs to exactly one clade. Branches can contain clades and other branches. Project clades can combine NCBI subtrees or exclude descendants assigned elsewhere. TimeTree supplies evolutionary distances.

## Identities and joins

[The database](data.md) uses stable string IDs for branches and clades. Parent IDs connect the branches. Each clade belongs to one branch. Species are identified by NCBI TaxID. Readable paths in the [taxonomy export](../data/support/site/project-taxonomy.json) are generated from those links. The [site population](../data/support/site/project-species.tsv.gz) gives each species’ scientific and display names, clade, TimeTree match and annotation and evaluation coverage.

For the purposes of this site, “taxonomy” always refers to these project relationships. “NCBI taxonomy” denotes the source hierarchy. Branches can be queried without parsing labels.

For example, count species with a measured T1 or T2 CDS window in every clade beneath Land plants.

```sql
SELECT c.id, c.label, count(a.key) AS species_with_windows
FROM branch_clades b
JOIN clades c ON c.id = b.clade_id
JOIN primary_species s ON s.clade_id = c.id
JOIN species p ON p.ncbi_taxid = s.ncbi_taxid
LEFT JOIN json_each(p.context, '$.reference_features') a
  ON a.key = 'cds' AND json_extract(a.value, '$[1][1]') > 0
WHERE b.branch_id = 'land-plants'
GROUP BY c.id, c.label
ORDER BY c.sort_order;
```

`reference_features` records cumulative results by evidence tier. Each entry contains the distinct intervals and complete 2,048 bp windows on the project reference. `branch_clades` includes both direct and deeper descendants exactly once per branch. When comparing totals choose disjoint branches. Land plants already includes Monocots.

## NCBI mapping

Resolve merged NCBI TaxIDs and subspecies to the accepted species. Use the NCBI ancestor IDs in `detail_ncbi_clade_rules` to match included subtrees and subtract exclusions. `detail_ncbi_taxa` names the boundaries. Each accepted identity has one `species.clade_id`. An “Other” clade is the remainder after removing the named groups. Sampling a species cannot change another species’ membership.

Clades balance useful distinctions and available species. Familiar mammal and flowering plant groups remain recognizable. Fungi and bacteria have finer divisions where broad groupings obscured hundreds of species. Virus groups have their own NCBI boundaries. Tailed phages form a particularly large group because a large share lack a family assignment. Neither project rank nor NCBI rank measures divergence.

## Presentation

The [tree](https://eric-czech.github.io/marin-glm/#view=taxonomy) shows **Root → Group → Clade → Species**. Within Eukaryotes the groups are Animals, Green plants, Fungi and Other eukaryotes. Bacteria, Archaea and Viruses are separate groups. Thin colored rails identify the top branches. The nested branches remain available in the selector and clade details.

Each mark counts one species from the same population and active subset as Annotations. Colored bands show evaluation selections and relatives reserved to protect those evaluations. Positions in the visual do not encode evolutionary distance. Open a clade to see representative names and individual species. The [matrix layouts](organism-views.md) determine how to combine or break out rows without changing the taxonomy.
