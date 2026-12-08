"use strict";

const reports = [
  {
    id: "evo-coverage",
    title: "Evo 1 and Evo 2 Evaluation Coverage",
    description: "Shows which species and genomic features Evo evaluated, which evaluations it shared, and where public benchmarks or evaluations built from existing annotations could provide comparable coverage.",
    matrix: "reports/evo-evaluation-coverage.html#embedded"
  },
  {
    id: "splits",
    title: "Genomic Benchmark Split Strategies",
    description: "Compares how genomic benchmarks divide data into training, validation, and test sets. Summarizes the split rules and any measured overlap between sets."
  }
];

function reportHref(id, params = {}) {
  return "#" + new URLSearchParams(id ? {view:"reports", report:id, ...params} : {view:"reports"});
}

function renderReportIndex(root, esc) {
  root.innerHTML = '<ul class="report-list">' + reports.map(r =>
    `<li><a href="${reportHref(r.id)}">${esc(r.title)}</a><p>${esc(r.description)}</p></li>`
  ).join("") + '</ul>';
}
