# Evaluation policy

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) opens with step 1,
**Define evaluation policy**. There are no later steps. The previous collection-wide
policy has been replaced by ten specific dataset–target selections: **seven ID,
three OD**. DeepSTARR has two targets, so the list contains nine evaluation entries.

ID is used for development monitoring. OD is reserved from training decisions for
primary reporting on held-out tasks or assays. Neither label certifies exclusion
of the evaluation sequences from pretraining. Quality, difficulty and a chromosome
split alone do not establish OD. Native training/validation/test rules remain in
the linked task records; an ID task can still have a protected reporting test set.

| Evaluation | Selection | Selected procedure / release scope |
| --- | --- | --- |
| Carbon / GENERator sequence continuation | ID | Carbon's 6,144-bp prompt and 30-base decoded continuation on the released reference panel. |
| Carbon coding ClinVar | ID | Released coding cohort, reference-genome lookup and terminal-base likelihood scoring. |
| DeepSTARR developmental activity | ID | Carbon scaled-activity regression and the original chromosome partitions. |
| DeepSTARR housekeeping activity | ID | The second reporter target on the same released constructs and partitions. |
| mRNABench EGFP mean ribosome loading | ID | Only `target_mrl_egfp_unmod`; sequence-only frozen-embedding regression. |
| mRNABench human transcript stability | ID | Sequence-only frozen-embedding regression of the stability-associated first principal component, not half-life in hours. |
| Carbon genomic NIAH | ID | Decoded exact retrieval, with length and difficulty reported separately; no auxiliary likelihood-preference selection. |
| TraitGym Mendelian | OD | Carbon's released 8,192-bp reference/alternate windows, matched-9 cohort and chromosome-weighted average precision; zero-shot. |
| RNAGym Li 2016 tRNA fitness | OD | Complete released yeast tRNA assay; zero-shot scoring on a fixed common eligible cohort. |
| BRCA2 saturation genome editing | OD | Huang et al. experimental results and Carbon-style centered-window likelihood scoring. Prepare and verify the scoring cohort, labels and sequence inputs from upstream results. |

BRCA2 is the only selected task requiring upstream input preparation. This is a
requirement on an OD task, not a third selection category. The source cohort is not
asserted identical to Carbon's unavailable retained table or Evo's filtered cohort.
Our reporting role differs from Carbon's historical development use. Public gated
releases remain eligible; absence from this deliberately small policy is not a
claim that another catalogue task is unavailable or unsuitable.

## Storage and rendering

`plan_steps`, `evaluation_policies` and `policy_selections` store the policy.
Each selection names exactly one task, source collection, protocol, ID/OD use and,
where applicable, target/cohort variant. Purpose, input preparation and primary
links are retained in SQLite and displayed in the table and marker tooltip. There
are no inherited collection selections, separate construction annotations or
unselected-task eligibility lists in the current policy.

The matrix starts from the same **unfiltered Evaluations projection**, training-data
columns and default Clade rows. Both call `coverageProjection` and the shared
row-index helpers. Planning adds selection outlines: dashed for ID, solid for OD.
Fill colors and shapes retain their task-type/source meanings. A marker is selected
only when its actual source protocol matches the selection; the same task's MSA,
probe, other-source or auxiliary diagnostic protocols are not inherited.

The summary counts organism-group / training-data combinations with selected tasks,
unique selected tasks by ID/OD, and tasks requiring input preparation. A task can
occur in several matrix positions without being counted several times. Organism
resolution changes the aggregation, not the underlying associations. Both matrices
retain the same three views; [organism definitions](organism-views.md) and
[training-data columns](training-data.md) remain independent of policy choices.

Checkboxes under **Selected tasks and protocols** adjust only the browser view.
Restoring the policy reinstates all ten published choices. Catalogue definitions,
source limitations, release reviews and other evaluations remain accessible from
Evaluations, Sources and Splits.
