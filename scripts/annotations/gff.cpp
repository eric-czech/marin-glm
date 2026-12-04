// Stream GFF3 or GTF by reference sequence. Coordinates in the output are
// half-open. No nucleotide sequences are read. Keep the evidence for each
// feature independent.
#include <zlib.h>

#include <algorithm>
#include <cctype>
#include <fstream>
#include <iostream>
#include <tuple>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
using Pos = long long;
using Interval = pair<Pos, Pos>;
using Row = tuple<string, Pos, Pos, char, string>;
struct Model {
  vector<Interval> exons, cds, left, right, intr;
  Pos lo = 0, hi = 0;
  char strand = '.';
  string parent, kind, review, cdsReview, problem;
  bool capped = false, inferred = false, pseudo = false, junction = false,
       partial = false, gene = false, partialCds = false;
};
bool has(const string& s, const string& tag) {
  return s.find(tag) != string::npos;
}
string attr(const string& a, const string& key) {
  size_t p = a.find(key + "=");
  if (p != string::npos && (p == 0 || a[p - 1] == ';')) {
    p += key.size() + 1;
    return a.substr(p, a.find(';', p) - p);
  }
  p = a.find(key + " \"");
  if (p == string::npos) return "";
  p += key.size() + 2;
  return a.substr(p, a.find('"', p) - p);
}
string rna(const string& k) {
  if (k == "tRNA" || k == "tRNA_gene") return "trna";
  if (k == "rRNA" || k == "rRNA_gene") return "rrna";
  if (k == "lncRNA" || k == "lnc_RNA" || k == "lincRNA" || k == "lncRNA_gene")
    return "lncrna";
  if (k == "snRNA" || k == "snRNA_gene") return "snrna";
  if (k == "snoRNA" || k == "snoRNA_gene") return "snorna";
  return "";
}
vector<string> split(const string& x, char c) {
  vector<string> out;
  size_t start = 0;
  for (size_t i = 0; i <= x.size(); i++)
    if (i == x.size() || x[i] == c) {
      out.push_back(x.substr(start, i - start));
      start = i + 1;
    }
  return out;
}
int main(int argc, char** argv) {
  if (argc != 6) return 2;
  ios::sync_with_stdio(false);
  unordered_map<string, Pos> sizes;
  set<string> excluded, seen;
  string line;
  ifstream report(argv[2]);
  while (getline(report, line)) {
    if (line.empty() || line[0] == '#') continue;
    auto v = split(line, '\t');
    if (v.size() < 9) continue;
    for (auto name : {v[4], v[6]}) {
      if (name == "na") continue;
      if (has(v[1], "patch") || v[1] == "alt-scaffold" ||
          has(v[7], "non-nuclear") || has(v[7], "ALT"))
        excluded.insert(name);
      if (isdigit(v[8][0])) sizes[name] = stoll(v[8]);
    }
  }
  unordered_map<string, string> verified;
  ifstream vf(argv[3]);
  while (getline(vf, line)) verified[line] = "C.review";
  string fam = argv[4], producer = argv[5], seq;
  bool organelle = false;
  Pos extent = 0;
  unordered_map<string, Model> models;
  auto flush = [&]() {
    if (seq.empty()) return;
    vector<Row> out;
    bool bound = !sizes.count(seq);
    Pos length = bound ? extent : sizes[seq];
    for (auto& entry : models) {
      auto& m = entry.second;
      auto it = models.find(m.parent);
      auto parent = it == models.end() ? nullptr : &it->second;
      bool pseudo = m.pseudo || (parent && parent->pseudo);
      string issue = organelle ? "O.nonprimary"
                     : pseudo  ? "O.pseudo"
                               : m.problem;
      auto emit = [&](const string& f, Interval x, string evidence) {
        if (!issue.empty()) evidence = issue;
        if (x.second <= x.first || x.first < 0 || x.second > length)
          evidence = "O.range";
        out.emplace_back(f, x.first, x.second, m.strand, evidence);
      };
      string basis = m.review.empty()
                         ? (m.inferred ? "P.model" : "O.provenance")
                         : m.review;
      string coding = m.cdsReview.empty() ? basis : m.cdsReview;
      if (m.partialCds || (fam == "carbon" && parent && parent->partial))
        coding = "O.partial";
      sort(m.cds.begin(), m.cds.end());
      Pos end = 0, total = 0;
      for (auto [l, h] : m.cds) {
        total += max(0LL, h - max(end, l));
        end = max(end, h);
      }
      if (total < 3) coding = "O.short";
      for (auto x : m.cds) emit("cds", x, coding);
      auto& ex = m.exons;
      if (ex.empty() && !m.gene) {
        ex = m.cds;
        ex.insert(ex.end(), m.left.begin(), m.left.end());
        ex.insert(ex.end(), m.right.begin(), m.right.end());
      }
      sort(ex.begin(), ex.end());
      string kind = m.kind;
      if (kind.empty() && parent) kind = parent->kind;
      if (!kind.empty() && !m.gene) {
        if (ex.empty() && m.hi > m.lo)
          emit(kind, {m.lo, m.hi}, basis);
        else
          for (auto x : ex) emit(kind, x, basis);
      }
      if (m.capped && !m.partial && (m.strand == '+' || m.strand == '-')) {
        Pos start = m.strand == '+' ? m.lo : m.hi - 1;
        emit("promoter", {start, start + 1}, "C.cap");
      }
      string junction = m.junction ? "C.junction" : basis;
      for (auto x : m.intr) emit("intron", x, junction);
      string utr = m.partial || m.partialCds ? "O.partial" : basis;
      for (auto x : m.left) emit("5utr", x, utr);
      for (auto x : m.right) emit("3utr", x, utr);
      if (ex.empty() || m.gene || fam == "carbon") continue;
      Pos prev = ex[0].second;
      for (auto [l, h] : ex) {
        if (l > prev) emit("intron", {prev, l}, junction);
        prev = max(prev, h);
        if (m.cds.empty() || (m.strand != '+' && m.strand != '-')) continue;
        Pos first = m.cds.front().first;
        if (l < first)
          emit(m.strand == '+' ? "5utr" : "3utr", {l, min(h, first)}, utr);
        if (h > end)
          emit(m.strand == '+' ? "3utr" : "5utr", {max(l, end), h}, utr);
      }
    }
    sort(out.begin(), out.end());
    out.erase(unique(out.begin(), out.end()), out.end());
    for (auto& [f, l, h, d, why] : out)
      cout << seq << '\t' << length << '\t' << bound << '\t' << f << '\t' << l
           << '\t' << h << '\t' << d << '\t' << why << '\n';
    models.clear();
    extent = 0;
  };
  gzFile fp = gzopen(argv[1], "rb");
  if (!fp) return 3;
  gzbuffer(fp, 1 << 18);
  char buf[65536];
  int missing = 0;
  while (gzgets(fp, buf, sizeof(buf))) {
    line = buf;
    while (line.back() != '\n' && gzgets(fp, buf, sizeof(buf))) line += buf;
    while (!line.empty() && (line.back() == '\n' || line.back() == '\r'))
      line.pop_back();
    if (line.empty()) continue;
    if (line == "##FASTA") break;
    if (line.rfind("##sequence-region ", 0) == 0) {
      auto a = split(line, ' ');
      if (a.size() == 4) sizes[a[1]] = stoll(a[3]);
    }
    if (line[0] == '#') continue;
    auto v = split(line, '\t');
    if (v.size() < 9) continue;
    auto &c = v[0], &method = v[1], &k = v[2], &a = v[8];
    if (c != seq) {
      flush();
      seq = c;
      seen.insert(c);
      organelle = excluded.count(c) || c == "chrM" || c == "MT" || c == "Pt" ||
                  c == "Mt" || c == "mitochondrial";
    }
    Pos l = stoll(v[3]) - 1, h = stoll(v[4]);
    extent = max(extent, h);
    if (k == "region" || k == "chromosome" || k == "scaffold" ||
        k == "supercontig") {
      if (l == 0) sizes.emplace(seq, h);
      if (has(a, "genome=mitochondrion") || has(a, "genome=chloroplast") ||
          has(a, "genome=plastid") || has(a, "genome=apicoplast"))
        organelle = true;
      continue;
    }
    if (fam == "gtf" && k == "stop_codon") k = "CDS";
    bool gene = k == "gene" || k == "ncRNA_gene" || k == "pseudogene";
    bool child = k == "CDS" || k == "exon" || k == "intron" ||
                 k == "five_prime_UTR" || k == "three_prime_UTR";
    if (!gene && !child && !has(k, "RNA") && !has(k, "transcript") &&
        k != "V_gene_segment" && k != "C_gene_segment")
      continue;
    string id = attr(a, "ID"), p = attr(a, "Parent"),
           tx = attr(a, "transcript_id");
    if (fam == "gtf") {
      id = gene ? attr(a, "gene_id") : tx;
      p = child ? tx : attr(a, "gene_id");
    }
    string target = child && !p.empty() ? p : id;
    if (target.empty()) target = "missing." + to_string(missing++);
    for (auto name : split(target, ',')) {
      auto& m = models[name];
      if (m.strand != '.' && v[6][0] != '.' && m.strand != v[6][0])
        m.problem = "O.mapping";
      m.strand = v[6][0];
      if (attr(a, "pseudo") == "true" || k == "pseudogene") m.pseudo = true;
      if (!child) {
        m.parent = p;
        m.lo = l;
        m.hi = h;
        m.gene = gene;
        for (auto field : {"gene_biotype", "transcript_type", "gene_type",
                           "transcript_biotype", "biotype", "ncrna_class"}) {
          auto type = attr(a, field);
          if (has(type, "pseudo")) m.pseudo = true;
          if (!rna(type).empty()) m.kind = rna(type);
        }
        if (!rna(k).empty()) m.kind = rna(k);
        if (!gene && has(attr(a, "experiment"), "cap analysis"))
          m.capped = true;
        if (has(a, "support for all annotated introns")) m.junction = true;
        if (has(a, "partial=true") ||
            (fam == "carbon" && gene && attr(a, "status") != "complete"))
          m.partial = true;
      }
      if ((k == "CDS" || !child) &&
          (has(a, "frameshifting indel") ||
           has(a, "unclassified transcription discrepancy") ||
           has(a, "unclassified translation discrepancy") ||
           has(a, "artificial frameshift") || has(a, "genome assembly error")))
        m.problem = "O.mapping";
      if (k == "CDS" && has(a, "partial=true")) m.partialCds = true;
      if (k != "exon") {
        if (fam != "submitted" || producer == "JGI" || has(a, "inference=") ||
            has(a, "model_evidence=") || has(a, "XM_") || has(a, "XR_") ||
            has(method, "Gnomon") || has(method, "scaffold") ||
            has(method, "GeneMark") || has(method, "scan") ||
            method == "cmsearch")
          m.inferred = true;
        string reason;
        if (verified.count(tx) || verified.count(attr(a, "Name")))
          reason = "C.review";
        if (has(a, "MANE Select") || has(a, "MANE Plus Clinical"))
          reason = "C.mane";
        if (fam == "gtf" && (attr(a, "level") == "1" ||
                             attr(a, "level") == "2" || has(method, "HAVANA")))
          reason = "C.havana";
        if (seq == "NC_000913.3" && has(a, "ECOCYC:") &&
            (k == "CDS" || !rna(k).empty()))
          reason = "C.ecocyc";
        if (producer == "PomBase" && method == "PomBase") reason = "C.pombase";
        if (producer == "dictyBase" && has(a, "dictyBase:") &&
            (k == "CDS" || k == "mRNA"))
          reason = "C.dicty";
        if (producer == "SGD" && has(a, "SGD:") && k == "CDS" &&
            !has(a, "dubious"))
          reason = "C.sgd";
        if (producer == "SGD" && has(a, "dubious")) m.problem = "O.dubious";
        if (k == "CDS" && verified.count(attr(a, "protein_id")))
          reason = "C.review";
        if (!reason.empty()) {
          if (k == "CDS") m.cdsReview = reason;
          if (!child && !gene) m.review = reason;
        }
      }
      Interval x = {l, h};
      if (k == "CDS") m.cds.push_back(x);
      if (k == "exon") m.exons.push_back(x);
      if (k == "intron") m.intr.push_back(x);
      if (k == "five_prime_UTR") m.left.push_back(x);
      if (k == "three_prime_UTR") m.right.push_back(x);
    }
  }
  int err;
  gzerror(fp, &err);
  gzclose(fp);
  if (err != Z_OK && err != Z_STREAM_END) return 4;
  flush();
  return 0;
}
