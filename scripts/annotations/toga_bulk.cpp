// TOGA BED12 and orthology tables share transcript IDs. Aggregate their
// within-release join using the same interval and tile unions as GFF.
#include <zlib.h>

#include <algorithm>
#include <fstream>
#include <iostream>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <vector>
using namespace std;
using Pos = long long;
vector<string> split(const string &s, char c) {
  vector<string> fields;
  size_t i = 0;
  while (i < s.size()) {
    size_t j = s.find(c, i);
    fields.push_back(s.substr(i, j - i));
    if (j == string::npos)
      break;
    i = j + 1;
  }
  return fields;
}
#include "counts.h"

template <class Fn> void rows(const char *path, Fn fn) {
  gzFile fp = gzopen(path, "rb");
  if (!fp)
    throw runtime_error(path);
  gzbuffer(fp, 1 << 18);
  char buf[1 << 15];
  while (gzgets(fp, buf, sizeof(buf))) {
    string line(buf);
    while (line.back() != '\n' && gzgets(fp, buf, sizeof(buf)))
      line += buf;
    while (!line.empty() && (line.back() == '\n' || line.back() == '\r'))
      line.pop_back();
    if (!line.empty() && line.front() != '#')
      fn(split(line, '\t'));
  }
  int err;
  gzerror(fp, &err);
  gzclose(fp);
  if (err != Z_OK && err != Z_STREAM_END)
    throw runtime_error("Incomplete gzip");
}

int main(int argc, char **argv) {
  if (argc != 5)
    return 2;
  Counts counts;
  counts.configure(argv[3]);
  unordered_set<string> supported = {"one2one", "one2many", "many2one",
                                     "many2many"};
  unordered_set<string> intact, contradicted, organelles;
  unordered_map<string, string> status = {{"255,50,50", "toga.lost"},
                                          {"130,130,130", "toga.missing"},
                                          {"0,200,255", "open.partial"},
                                          {"255,160,120", "open.loss"},
                                          {"159,129,112", "open.paralog"}};
  ifstream refs(argv[4]);
  string seq;
  while (getline(refs, seq))
    organelles.insert(seq);
  int serial = 0;
  try {
    rows(argv[2], [&](const auto &v) {
      if (v.size() != 5)
        throw runtime_error("Invalid orthology table");
      if (v[3] == "None" || v[3] == "q_transcript")
        return;
      if (supported.count(v[4]))
        intact.insert(v[3]);
      else
        contradicted.insert(v[3]);
    });
    rows(argv[1], [&](const auto &v) {
      if (v.size() != 12)
        throw runtime_error("Invalid BED12");
      ++serial;
      string id = v[3];
      string q = status.count(v[8]) ? status.at(v[8]) : "open.orth";
      if (v[8] == "0,0,200" && intact.count(id) && !contradicted.count(id))
        q = "toga.orth";
      Pos a = stoll(v[1]), b = stoll(v[2]);
      auto sizes = split(v[10], ','), offsets = split(v[11], ',');
      vector<pair<Pos, Pos>> blocks;
      char strand = v[5][0];
      bool valid = a >= 0 && b > a && a == stoll(v[6]) && b == stoll(v[7]) &&
                   (strand == '+' || strand == '-') && !sizes.empty() &&
                   sizes.size() == offsets.size() &&
                   sizes.size() == stoull(v[9]);
      Pos length = 0, end = a;
      if (valid)
        for (size_t i = 0; i < sizes.size(); ++i) {
          Pos lo = a + stoll(offsets[i]), hi = lo + stoll(sizes[i]);
          if (lo < end || hi <= lo || hi > b || (!i && lo != a))
            valid = false;
          end = hi;
          length += hi - lo;
          blocks.emplace_back(lo, hi);
        }
      counts.begin(v[0], b, true);
      if (!valid || end != b) {
        counts.add("cds", a, b, strand, id, serial, "O.mapping");
        return;
      }
      if (length < 3)
        q = "O.short";
      if (organelles.count(v[0]) || v[0] == "MT" || v[0] == "chrM" ||
          v[0] == "chrMT" || v[0].find("_alt") != string::npos ||
          v[0].find("_patch") != string::npos)
        q = "O.nonprimary";
      end = a;
      for (auto [lo, hi] : blocks) {
        if (lo > end) {
          string g = q == "toga.orth" ? "toga.gap" : q;
          if (lo - end <= 5 && q[0] != 'O')
            g = "O.microgap";
          counts.add("intron", end, lo, strand, id, serial, g);
        }
        counts.add("cds", lo, hi, strand, id, serial, q);
        end = hi;
      }
    });
    if (!serial || intact.empty())
      throw runtime_error("No matching input rows");
    counts.write();
  } catch (const exception &e) {
    cerr << e.what() << "\n";
    return 3;
  }
}
