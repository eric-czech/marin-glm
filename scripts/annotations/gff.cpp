// Stream GFF3 or GTF by reference sequence. Coordinates in the output are
// half-open. No nucleotide sequences are read. Keep the evidence for each
// feature independent.
#include <zlib.h>

#include <algorithm>
#include <cctype>
#include <cmath>
#include <fstream>
#include <iostream>
#include <set>
#include <string>
#include <tuple>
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
  string accession, protein, geneid, method, name, flags, support, confidence,
      inference;
  vector<tuple<Pos, Pos, int>> phases;
  bool domain = false, product = false, capped = false, inferred = false,
       pseudo = false, junction = false, partial = false, gene = false,
       partialCds = false;
};
// Other distributors can embed NM_ or NR_ inside an unrelated hashed ID.
bool refTranscript(const string &s) {
  auto i = s.rfind("transcript:", 0) == 0 ? size_t(11) : size_t(0);
  if (s.compare(i, 3, "NM_") && s.compare(i, 3, "NR_")) return false;
  i += 3;
  if (i == s.size() || !isdigit((unsigned char)s[i])) return false;
  while (i < s.size() && isdigit((unsigned char)s[i])) ++i;
  if (i == s.size()) return true;
  return s[i] == '.' && i+1 < s.size() &&
         s.find_first_not_of("0123456789", i+1) == string::npos;
}
bool has(const string &s, const string &tag) {
  return s.find(tag) != string::npos;
}
string attr(const string &a, const string &key) {
  size_t p = a.find(key + "=");
  if (p != string::npos && (p == 0 || a[p - 1] == ';')) {
    p += key.size() + 1;
    return a.substr(p, a.find(';', p) - p);
  }
  p = a.find(key + " \"");
  if (p == string::npos)
    return "";
  p += key.size() + 2;
  return a.substr(p, a.find('"', p) - p);
}
// Support must be attached to this transcript by the submitting pipeline.
string warehouseSupport(string method, const string &a) {
  transform(method.begin(), method.end(), method.begin(),
            [](unsigned char c) { return tolower(c); });
  if (method == "maker") {
    string score = attr(a, "_AED");
    if (score.empty()) return "";
    char *end = nullptr;
    double value = strtod(score.c_str(), &end);
    if (end == score.c_str() + score.size()) {
      if (value >= 0 && value < .5) return "gwh.aed";
      if (value == 1) return "gwh.unsupported";
    }
  }
  if (method == "geta") {
    // Transcript_Ratio measures relative isoform abundance. It can be
    // 100% even if a single prediction has no alignment evidence.
    string source = attr(a, "source");
    for (const string prefix : {"transfrag", "genewise"})
      if (source.rfind(prefix, 0) == 0 && source.size() > prefix.size() &&
          isdigit(static_cast<unsigned char>(source[prefix.size()])))
        return "gwh.geta";
  }
  return "";
}
// GWH may replace Mt/Pt sequence names with opaque accessions in column 1.
bool warehouseOrganelle(string name) {
  transform(name.begin(), name.end(), name.begin(),
            [](unsigned char c) { return tolower(c); });
  string root = name.substr(0, name.find_first_of("._-"));
  return root == "mt" || root == "pt" || root == "chrm" || root == "chrmt" ||
         root == "chrpt" || root == "mitochondrion" || root == "mitochondrial" ||
         root == "chloroplast" || root == "plastid";
}
string rna(const string &k) {
  if (k == "tRNA" || k == "tRNA_gene")
    return "trna";
  if (k == "rRNA" || k == "rRNA_gene")
    return "rrna";
  if (k == "lncRNA" || k == "lnc_RNA" || k == "lincRNA" || k == "lncRNA_gene")
    return "lncrna";
  if (k == "snRNA" || k == "snRNA_gene")
    return "snrna";
  if (k == "snoRNA" || k == "snoRNA_gene")
    return "snorna";
  return "";
}
vector<string> split(const string &x, char c) {
  vector<string> out;
  size_t start = 0;
  for (size_t i = 0; i <= x.size(); i++)
    if (i == x.size() || x[i] == c) {
      out.push_back(x.substr(start, i - start));
      start = i + 1;
    }
  return out;
}
#include "counts.h"
int main(int argc, char **argv) {
  if (argc != 6 && argc != 8 && argc != 9 && argc != 10)
    return 2;
  const bool tier = argc >= 8, summary = argc >= 9;
  Counts counts;
  if (summary) counts.configure(argv[8]);
  unordered_map<string,string> families;
  if (argc == 10) {
    ifstream table(argv[9]);
    if (!table) return 2;
    string id, kind;
    while(table>>id>>kind) families[id]=kind;
  }
  ofstream meta;
  int serial = 0;
  if (tier)
    meta.open(argv[6]);
  string distributor = tier ? argv[7] : "";
  ios::sync_with_stdio(false);
  unordered_map<string, Pos> sizes;
  set<string> excluded, seen;
  string line;
  ifstream report(argv[2]);
  while (getline(report, line)) {
    if (line.empty() || line[0] == '#')
      continue;
    auto v = split(line, '\t');
    if (tier && v.size() == 4) {
      if (v[2] == "0")
        sizes[v[0]] = stoll(v[1]);
      if (v[3] == "1")
        excluded.insert(v[0]);
      continue;
    }
    if (v.size() < 9)
      continue;
    for (auto name : {v[4], v[6]}) {
      if (name == "na")
        continue;
      if (has(v[1], "patch") || v[1] == "alt-scaffold" ||
          has(v[7], "non-nuclear") || has(v[7], "ALT"))
        excluded.insert(name);
      if (isdigit(v[8][0]))
        sizes[name] = stoll(v[8]);
    }
  }
  unordered_map<string, string> verified;
  ifstream vf(argv[3]);
  while (getline(vf, line)) {
    if (!tier) {
      verified[line] = "C.review";
      continue;
    }
    auto v = split(line, '\t');
    if (v.size() == 5)
      verified[v[0] + "|" + v[1] + "|" + v[2]] = v[3] + ":" + v[4];
  }
  string fam = argv[4], producer = argv[5], seq;
  bool organelle = false;
  Pos extent = 0;
  unordered_map<string, Model> models;
  auto flush = [&]() {
    if (seq.empty())
      return;
    vector<Row> out;
    bool bound = !sizes.count(seq);
    Pos length = bound ? extent : sizes[seq];
    if (summary) counts.begin(seq, length, bound);
    vector<pair<Pos, string>> order;
    for (auto &entry : models)
      order.emplace_back(entry.second.lo, entry.first);
    sort(order.begin(), order.end());
    for (auto &key : order) {
      auto &entry = *models.find(key.second);
      auto &m = entry.second;
      auto it = models.find(m.parent);
      auto parent = it == models.end() ? nullptr : &it->second;
      bool pseudo = m.pseudo || (parent && parent->pseudo);
      string issue = organelle ? "O.nonprimary"
                     : pseudo  ? "O.pseudo"
                               : m.problem;
      string status;
      string acc = m.accession.empty() ? "-" : m.accession;
      string prot = m.protein.empty() ? "-" : m.protein;
      if (tier && distributor == "RefSeq" && !(prot == "-" && acc == "-")) {
        auto hit = verified.find(m.geneid + "|" + acc + "|" + prot);
        if (hit != verified.end())
          status = hit->second;
      }
      string gb = status.empty() ? "" : status.substr(status.find(":") + 1);
      bool recorded = false;
      set<tuple<string, Pos, Pos>> seen;
      auto emit = [&](const string &f, Interval x, string evidence) {
        if (!issue.empty())
          evidence = issue;
        if (x.second <= x.first || x.first < 0 || x.second > length)
          evidence = "O.range";
        if (tier) {
          if (!seen.emplace(f, x.first, x.second).second)
            return;
          if (f == "intron" && x.second - x.first <= 5 && evidence[0] != 'O')
            evidence = "O.microgap";
          if (summary) {
            if (!recorded) {++serial;recorded=true;}
            counts.add(f, x.first, x.second, m.strand, entry.first, serial, evidence);
            return;
          }
          if (!recorded) {
            if (m.partial)
              m.flags += ";partial_rna";
            if (m.partialCds)
              m.flags += ";partial_cds";
            if (m.capped)
              m.flags += ";cap";
            if (m.domain)
              m.flags += ";domain";
            if (!status.empty())
              m.flags += ";" + status;
            if (!m.support.empty())
              m.flags += ";" + m.support;
            if (!m.inference.empty())
              m.flags += ";" + m.inference;
            if (fam == "carbon" && parent)
              m.flags += ";" +
                         string(parent->partial ? "incomplete" : "complete") +
                         ";confidence=" + parent->confidence;
            meta << entry.first << '\t' << m.method << '\t' << m.flags << '\t'
                 << m.name << '\t' << prot << '\t' << m.parent << '\n';
            ++serial;
            recorded = true;
          }
          cout << seq << '\t' << length << '\t' << bound << '\t' << f << '\t'
               << x.first << '\t' << x.second << '\t' << m.strand << '\t'
               << evidence << '\t' << serial - 1 << '\n';
        } else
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
      if (total < 3)
        coding = "O.short";
      bool frame = false;
      if (tier) {
        auto &phases = m.phases;
        sort(phases.begin(), phases.end());
        if (m.strand == '-')
          reverse(phases.begin(), phases.end());
        Pos bases = 0;
        for (auto [l, h, phase] : phases) {
          if (phase >= 0 && (phase + bases) % 3)
            frame = true;
          bases += h - l;
        }
        frame = frame || total != bases || total % 3;
        if (frame)
          m.flags += ";frame_check";
        for (auto x : m.cds)
          if (!m.exons.empty() &&
              none_of(m.exons.begin(), m.exons.end(), [&](auto e) {
                return e.first <= x.first && x.second <= e.second;
              }))
            frame = true;
        string infer = m.inference;
        if (distributor == "Carbon-A") {
          double score = -1;
          if (parent && !parent->confidence.empty()) {
            char *end = nullptr;
            score = strtod(parent->confidence.c_str(), &end);
            if (*end != '\0')
              score = -1;
          }
          coding = score < 0 || score > 1 || !isfinite(score) ? "open.score"
                   : score >= 0.1                             ? "carbon.pass"
                                                              : "carbon.below";
          if (parent && parent->partial)
            coding = "open.partial";
        } else {
          string method = m.method;
          bool reviewed = has(status, "REVIEWED") || has(gb, "R");
          bool validated = has(status, "VALIDATED");
          bool protein = has(m.support, " Protein");
          bool full = has(m.support, "100%25 coverage") ||
                      has(m.support, "100% coverage");
          if (method == "Gnomon" || !m.support.empty()) {
            if (m.support.empty())
              basis = "open.gnomon";
            else if (has(m.support, "ab initio") && !full && !protein &&
                     !m.junction)
              basis = "model.ab";
            else
              basis = "ref.align";
          } else if (method == "BestRefSeq" || refTranscript(acc))
            basis = "ref.placement";
          else if (has(method, "cmsearch") || has(method, "tRNAscan") ||
                   has(infer, "INFERNAL") || has(method, "Rfam") ||
                   has(method, "RNAmmer") || has(method, "RFAM"))
            basis = "rna.profile";
          else if (has(method, "Homology") ||
                   (has(method, "HMM") && !has(method, "Glimmer") && !has(method, "GeneMark")) ||
                   has(infer, "similar to AA") || has(infer, "protein motif") ||
                   has(infer, "profile:") || m.domain)
            basis = "model.homology";
          else if (has(method, "GeneMark") || has(method, "GlimmerHMM") || has(method, "Augustus") ||
                   has(infer, "ab initio") || has(method, "Prodigal"))
            basis = "model.ab";
          else if (producer == "JGI" && m.kind.empty())
            basis = "jgi.models";
          else if (producer == "PomBase")
            basis = "C.pombase";
          else if (fam == "helminths" || fam == "timema")
            basis = "P." + fam;
          else if (has(infer, "similar to RNA") || has(infer, "alignment") ||
                   has(infer, "transcript"))
            basis = "model.align";
          else if (distributor == "Phytozome")
            basis = "plant.inspect";
          else if (distributor == "Ensembl" && method == "ensembl")
            basis = "ensembl.align";
          else
            basis = "open.origin";
          // A submitted model may name its method only in a Note. Use
          // that method for this model, never the neighboring models.
          if (basis=="open.origin" && (distributor=="GenBank" || distributor=="RefSeq" || distributor=="Genome Warehouse")) {
            string notes=m.flags;
            transform(notes.begin(),notes.end(),notes.begin(),[](unsigned char c){return tolower(c);});
            set<string> sources;
            size_t at=0;
            while ((at=notes.find("source:",at))!=string::npos) {
              at+=7;
              sources.insert(notes.substr(at,notes.find_first_of(";%,|~",at)-at));
            }
            string tag=sources.size()==1 ? *sources.begin() : "";
            if (sources.empty() && distributor == "Genome Warehouse") {
              tag=method;
              transform(tag.begin(),tag.end(),tag.begin(),[](unsigned char c){return tolower(c);});
            }
            if (has(infer,"similar to DNA sequence:") || tag=="miniprot")
              basis="model.align";
            else if (distributor=="Genome Warehouse" &&
                     ((tag.rfind("barrnap:",0)==0 && m.kind=="rrna") ||
                      (tag=="maker" && m.kind=="trna" && entry.first.rfind("trnascan-",0)==0)))
              basis="rna.profile";
            else if (tag=="gemoma")basis="submit.homolog";
            else if (tag=="augustus" || tag=="genemark.hmm" || tag=="genemark.hmm3" ||
                     tag=="gmst" || tag=="helixer" || tag=="glimmerhmm" || tag=="genscan" ||
                     (distributor=="Genome Warehouse" && tag=="transdecoder"))
              basis="model.ab";
            else if (tag=="maker" || tag=="evm" || tag=="funannotate" || tag=="braker" || tag=="mikado")
              basis="submit.build";
            else if (distributor=="Genome Warehouse" && (tag=="pasa" || tag=="cufflinks" || tag=="exonerate"))
              basis="model.align";
            else if (distributor=="Genome Warehouse" && (tag=="braker2" || tag=="braker3" ||
                     tag=="geta" || tag=="fgenesh++" || tag=="eviann"))
              basis="submit.build";
            else if (distributor=="Genome Warehouse" && (tag=="augustus_masked" ||
                     tag=="augus" || tag=="geneid_v1.4"))
              basis="model.ab";
            else if (distributor=="Genome Warehouse" && tag=="." &&
                     (entry.first.rfind("evm.model.", 0)==0 ||
                      m.name.rfind("EVM_prediction_", 0)==0))
              basis="submit.build";
            else if (distributor=="Genome Warehouse" && tag=="." &&
                     entry.first.rfind("augustus", 0)==0 && entry.first.size()>8 &&
                     isdigit(static_cast<unsigned char>(entry.first[8])))
              basis="model.ab";
            else if (tag=="liftoff")basis="submit.lift";
            else if (tag=="isoseq" || tag=="rnaseq")basis="model.align";
            else if ((tag=="trnascan-se" || tag=="rnammer-1.2" || tag=="barrnap" ||
                      tag=="aragorn") && (m.kind=="trna" || m.kind=="rrna"))
              basis="rna.profile";
          }
          if (validated)
            basis = "ref.valid";
          if (reviewed)
            basis = "ref.review";
          if (!m.review.empty() && m.review != "C.review")
            basis = m.review;
          coding = m.cdsReview.empty() ? basis : m.cdsReview;
          if (coding == "ref.align" && full && protein &&
              (m.junction || m.exons.size() == 1))
            coding = "ref.triple";
          if (coding == "ref.valid" && has(gb, "F") &&
              (has(gb, "J") || has(gb, "C")))
            coding = "ref.full";
        }
        if (frame)
          coding = "open.frame";
        if (m.partialCds || (parent && fam == "carbon" && parent->partial))
          coding = "open.partial";
        if (total < 3)
          coding = "O.short";
      }
      for (auto x : m.cds)
        emit("cds", x, coding);
      auto &ex = m.exons;
      if (ex.empty() && !m.gene) {
        ex = m.cds;
        ex.insert(ex.end(), m.left.begin(), m.left.end());
        ex.insert(ex.end(), m.right.begin(), m.right.end());
      }
      sort(ex.begin(), ex.end());
      string kind = m.kind;
      if (kind.empty() && parent)
        kind = parent->kind;
      if (!kind.empty() && !m.gene) {
        // Only a family explicitly attached by the submitter can support
        // a claim. A different whole-RNA class conflicts with the call.
        string label=basis;
        size_t at=m.flags.find("RFAM=RF");
        if (at!=string::npos) {
          auto ref=families.find(m.flags.substr(at+5,7));
          if (ref!=families.end()) {
            if (ref->second!=kind)label="exclude.rna_type";
            else if(label=="open.origin")label="rna.profile";
          }
        }
        if (ex.empty() && m.hi > m.lo)
          emit(kind, {m.lo, m.hi}, label);
        else
          for (auto x : ex)
            emit(kind, x, label);
      }
      if (m.capped && !m.partial && (m.strand == '+' || m.strand == '-')) {
        Pos start = m.strand == '+' ? m.lo : m.hi - 1;
        emit("promoter", {start, start + 1}, "C.cap");
      }
      string junction = m.junction ? "C.junction" : basis;
      if (tier && has(gb, "J"))
        junction = "ref.gb_junction";
      for (auto x : m.intr)
        emit("intron", x, junction);
      string utr = m.partial || m.partialCds ? "O.partial" : basis;
      if (tier && (m.partial || m.partialCds || frame))
        utr = "open.ends";
      auto flank = [&](string f, Interval x) {
        string rule = utr;
        if (tier && (utr == "ref.valid" || utr == "ref.review")) {
          rule = has(gb, "F") || has(gb, f == "5utr" ? "5" : "3") ? "ref.end"
                                                                  : "ref.flank";
        }
        emit(f, x, rule);
      };
      for (auto x : m.left)
        flank("5utr", x);
      for (auto x : m.right)
        flank("3utr", x);
      if (ex.empty() || m.gene || fam == "carbon")
        continue;
      Pos prev = ex[0].second;
      for (auto [l, h] : ex) {
        if (l > prev)
          emit("intron", {prev, l}, junction);
        prev = max(prev, h);
        if (m.cds.empty() || (m.strand != '+' && m.strand != '-'))
          continue;
        Pos first = m.cds.front().first;
        if (l < first)
          flank(m.strand == '+' ? "5utr" : "3utr", {l, min(h, first)});
        if (h > end)
          flank(m.strand == '+' ? "3utr" : "5utr", {max(l, end), h});
      }
    }
    sort(out.begin(), out.end());
    out.erase(unique(out.begin(), out.end()), out.end());
    for (auto &[f, l, h, d, why] : out)
      cout << seq << '\t' << length << '\t' << bound << '\t' << f << '\t' << l
           << '\t' << h << '\t' << d << '\t' << why << '\n';
    models.clear();
    extent = 0;
  };
  gzFile fp = gzopen(argv[1], "rb");
  if (!fp)
    return 3;
  gzbuffer(fp, 1 << 18);
  char buf[65536];
  int missing = 0;
  while (gzgets(fp, buf, sizeof(buf))) {
    line = buf;
    while (line.back() != '\n' && gzgets(fp, buf, sizeof(buf)))
      line += buf;
    while (!line.empty() && (line.back() == '\n' || line.back() == '\r'))
      line.pop_back();
    if (line.empty())
      continue;
    if (line == "##FASTA")
      break;
    if (line.rfind("##sequence-region ", 0) == 0) {
      auto a = split(line, ' ');
      if (a.size() == 4)
        sizes[a[1]] = stoll(a[3]);
    }
    if (distributor == "Genome Warehouse" && line.rfind("#OriSeqID=", 0) == 0) {
      auto parts = split(line, '\t');
      if (parts.size() >= 2 && parts[1].rfind("Accession=", 0) == 0 &&
          warehouseOrganelle(parts[0].substr(10)))
        excluded.insert(parts[1].substr(10));
    }
    if (line[0] == '#')
      continue;
    auto v = split(line, '\t');
    if (v.size() < 9)
      continue;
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
      if (l == 0)
        sizes.emplace(seq, h);
      if (has(a, "genome=mitochondrion") || has(a, "genome=chloroplast") ||
          has(a, "genome=plastid") || has(a, "genome=apicoplast"))
        organelle = true;
      continue;
    }
    if (distributor == "Genome Warehouse") {
      if (k == "five_prime_utr" || k == "5'UTR") k = "five_prime_UTR";
      if (k == "three_prime_utr" || k == "3'UTR") k = "three_prime_UTR";
    }
    bool stop = k == "stop_codon";
    // UCSC's AUGUSTUS GTF includes the stop in its CDS rows.
    if (stop && distributor == "GenArk AUGUSTUS") continue;
    if (fam == "gtf" && k == "stop_codon")
      k = "CDS";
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
    if (target.empty())
      target = "missing." + to_string(missing++);
    for (auto name : split(target, ',')) {
      // NCBI can put multiple protein products directly under a gene.
      // Join CDS pieces within each product. Distinct products can overlap
      // without invalidating each other's coordinates.
      if (tier && k == "CDS" && !p.empty() && models.count(name)) {
        const auto &g = models.at(name);
        string protein = attr(a, "protein_id");
        if (g.gene && !protein.empty() && !g.protein.empty() && protein != g.protein) {
          string base = name;
          name += "|" + protein;
          auto &product = models[name];
          product.parent = base;
          product.gene = true;
        }
      }
      auto &m = models[name];
      if (m.strand != '.' && v[6][0] != '.' && m.strand != v[6][0])
        m.problem = "O.mapping";
      m.strand = v[6][0];
      if (attr(a, "pseudo") == "true" || k == "pseudogene" ||
          (distributor == "Genome Warehouse" && attr(a, "Pseudo") == "TRUE"))
        m.pseudo = true;
      if (!child) {
        m.parent = p;
        m.lo = l;
        m.hi = h;
        m.gene = gene;
        for (auto field : {"gene_biotype", "transcript_type", "gene_type",
                           "transcript_biotype", "biotype", "ncrna_class"}) {
          auto type = attr(a, field);
          if (type=="nontranslating_CDS" || type=="non_translating_CDS")
            m.problem="O.mapping";
          if (has(type, "pseudo"))
            m.pseudo = true;
          if (!rna(type).empty())
            m.kind = rna(type);
        }
        if (!rna(k).empty())
          m.kind = rna(k);
        // Only decode an Rfam family already identified on the submitted locus.
        if (distributor == "Genome Warehouse" && k == "ncRNA" && method == "Rfam") {
          auto family = families.find(attr(a, "rfam-acc"));
          if (family != families.end()) {
            m.flags += ";RFAM=" + family->first;
            if (m.kind.empty()) m.kind = family->second;
          }
        }
        if (!gene && has(attr(a, "experiment"), "cap analysis"))
          m.capped = true;
        if (has(a, "support for all annotated introns"))
          m.junction = true;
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
      m.partialCds |= has(a,"cds_start_NF") || has(a,"cds_end_NF");
      m.partial |= has(a,"mRNA_start_NF") || has(a,"mRNA_end_NF");
      if (distributor == "Genome Warehouse" && k == "mRNA") {
        m.review = warehouseSupport(method, a);
        for (auto key : {"Integrity", "integrity"}) {
          auto integrity = attr(a, key);
          if (integrity == "5prime_partial" || integrity == "3prime_partial" ||
              integrity == "internal")
            m.partialCds = true;
        }
      }
      if (k == "CDS" && has(a, "partial=true"))
        m.partialCds = true;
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
        if (has(a, "MANE Select") || has(a, "MANE Plus Clinical") || has(a,"MANE_Select") || has(a,"MANE_Plus_Clinical"))
          reason = "C.mane";
        if (fam == "gtf" && (attr(a, "level") == "1" ||
                             attr(a, "level") == "2" || has(method, "HAVANA")))
          reason = "C.havana";
        if (seq == "NC_000913.3" && has(a, "ECOCYC:") &&
            (k == "CDS" || !rna(k).empty()))
          reason = "C.ecocyc";
        if (producer == "PomBase" && method == "PomBase")
          reason = "C.pombase";
        if (producer == "dictyBase" && has(a, "dictyBase:") &&
            (k == "CDS" || k == "mRNA"))
          reason = "C.dicty";
        if (producer == "SGD" && has(a, "SGD:") && k == "CDS" &&
            !has(a, "dubious"))
          reason = "C.sgd";
        if (producer == "SGD" && has(a, "dubious"))
          m.problem = "O.dubious";
        if (k == "CDS" && verified.count(attr(a, "protein_id")))
          reason = "C.review";
        if (!reason.empty()) {
          if (k == "CDS")
            m.cdsReview = reason;
          if (!child && !gene)
            m.review = reason;
        }
      }
      Interval x = {l, h};
      if (tier && (!child || k == "CDS")) {
        if (!child || m.method.empty() || m.gene)
          m.method = method;
        auto field = [&](string key, string &val) {
          auto v = attr(a, key);
          if (!v.empty())
            val = v;
        };
        if (!child)
          field("Name", m.name);
        field("confidence", m.confidence);
        field("model_evidence", m.support);
        field("inference", m.inference);
        if (!tx.empty())
          m.accession = tx;
        field("protein_id", m.protein);
        size_t g = a.find("GeneID:");
        if (g != string::npos) {
          g += 7;
          m.geneid = a.substr(g, a.find_first_not_of("0123456789", g) - g);
        }
        if (k == "CDS") {
          m.phases.emplace_back(l, h,
                                stop || v[7] == "." ? -1 : atoi(v[7].c_str()));
          m.domain |= has(a, "PFAM:") || has(a, "InterPro:");
        }
        for (auto tag :
             {"exception", "experiment", "transl_except", "RFAM", "Note"}) {
          string flag = attr(a, tag);
          if (string(tag) == "RFAM") {
            size_t off = a.find("RFAM:RF");
            if (off != string::npos)
              flag = a.substr(off + 5, 7);
          }
          if (string(tag) == "Note" &&
              ((distributor != "GenBank" && distributor != "RefSeq") || !has(flag, "source")))
            continue;
          if (!flag.empty() && !has(m.flags, flag))
            m.flags += ";" + string(tag) + "=" + flag;
        }
      }
      if (k == "CDS")
        m.cds.push_back(x);
      if (k == "exon")
        m.exons.push_back(x);
      if (k == "intron")
        m.intr.push_back(x);
      if (k == "five_prime_UTR")
        m.left.push_back(x);
      if (k == "three_prime_UTR")
        m.right.push_back(x);
    }
  }
  int err;
  gzerror(fp, &err);
  gzclose(fp);
  if (err != Z_OK && err != Z_STREAM_END)
    return 4;
  flush();
  if (summary) counts.write();
  return 0;
}
