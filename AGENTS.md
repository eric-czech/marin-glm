# Planning page

- Edit [docs/training-plan.md](docs/training-plan.md) for manual and prompted changes to the Planning page. The document's opening level-one heading supplies the page title. Level-two headings appear in the contents sidebar.
- Install the build dependency with `python -m pip install -r requirements-build.txt`, then run `python scripts/build.py` from the repository root. The build renders the Markdown into `index.html`. Open `index.html#view=plan` to check the result.
- Commit the Markdown and regenerated `index.html` together. Make copy edits in the Markdown source. The catalogue workflow rebuilds the site and checks that the committed HTML matches the output.
- Edit [site/planning-abstract.html](site/planning-abstract.html) for figure changes. The standalone link in the Markdown Abstract section also generates the embedded figure during the build. Keep that link in its own paragraph.
