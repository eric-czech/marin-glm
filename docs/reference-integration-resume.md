# Resume the reference annotation integration

The December 17 pause preserves the unfinished coordinate release. The project catalog and GitHub Pages continue to serve the last published release. The `codex/reference-release` branch carries the integration code, verification tools, and verified primary-reference choices.

## Restore the working state

1. Start the existing `eac-dev-1` GCE VM with its persistent disk still attached. Check SSH access, free disk, and available memory on both VMs. Most comparison and source replay work runs there. The persistent oa-dev-2 checkout is at `/home/exedev/repos/marin-glm`. Use the Mac for orchestration.
2. Fetch the latest GitHub main and the integration branch. Keep any simultaneous site edits. Run `python scripts/catalog_checkpoint.py restore` from an authenticated project checkout if the untracked local working database is missing or behind the private Hugging Face checkpoint manifest. The tool verifies the private checkpoint and its SHA-256. Use `MARIN_CATALOG_SNAPSHOT` to point integration commands at that working file.
3. Read `MODEL-HANDOFF.md`, `PARALLEL-CHECKPOINT.md`, and the December 17 pause notes under `data/support/cache/reference-release`. On oa-dev-2, `pause-20261217/local` holds the checked helpers and notes, and `pause-20261217/gce` holds the checked GCE service definitions, frozen job inputs, and completed shared fish and shellfish comparison proofs. The original GCE checkout remains at `/home/eczech/marin-glm-compute`. Verify the supplied SHA-256 manifests before restoring files.
4. Compare completed receipts with the restored catalog before launching or registering batches. Restart only the named services needed. Keep existing geometry checks. Skip completed work only after checking that its receipt matches the frozen inputs and its output bytes. Keep catalog writes serial, then verify and mirror the new checkpoint.

## Continue verification and release

- Use the selected versioned assembly for each species. Start with exact molecule identity and run reciprocal alignments only where needed. Preserve original coordinates, strand, phase where supplied, and source provenance. Record why a feature could only be partly placed or could not be placed.
- The checked lungfish PAF shards are mirrored separately under `lungfish/portable/temporary-vm-checkpoints`. Keep both original 2bit files and the frozen query plans. Restart from the saved service definitions so completed shards are verified and reused. A compressed PAF without its matching verified receipt needs to be rebuilt.
- Continue independent readback before registration. Keep the original evidence tiers and approved scope. When all in-scope evidence is accounted for, verify the final catalog and its files at a single checkpoint, rebuild the affected site views from that release, deploy, and verify the live totals.

