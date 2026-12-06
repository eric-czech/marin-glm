// Optional GFF summary mode. Sort once per class, then count exact and
// cumulative tiers on the same coordinate system used in tier_counts.py.
#include <map>
struct Counts {
  using Location = tuple<int, Pos, Pos, char, int>;
  struct Why {
    long n=0;
    int last=-1;
    string example;
  };
  struct Bucket {
    long models=0;
    int last=-1;
    map<string, Why> reasons;
  };
  struct Class {
    vector<Location> intervals;
    Bucket tier[5];
  };
  unordered_map<string,int> rules, seqs;
  unordered_map<string,string> aliases;
  map<string,Class> classes;
  vector<Pos> lengths;
  vector<bool> bounds;
  bool model_aliases=false;
  int sequence;
  void configure(const char *filename){
    ifstream file(filename);
    string line;
    while(getline(file,line)){
      auto v=split(line,'\t');
      if(v.size()==2)rules[v[0]]=stoi(v[1]);
      else if(v.size()==4){
        aliases[v[0]+"\t"+v[1]+"\t"+v[2]]=v[3];
        model_aliases|=v[0]!="*";
      }else throw runtime_error("Invalid count configuration");
    }
  }
  void begin(const string &s, Pos length, bool bound){
    auto r=seqs.emplace(s,seqs.size());
    sequence=r.first->second;
    if(r.second){
      lengths.push_back(length);
      bounds.push_back(bound);
    }else{
      lengths[sequence]=max(lengths[sequence],length);
      bounds[sequence]=bounds[sequence]||bound;
    }
  }
  void add(const string &f, Pos lo, Pos hi, char strand, const string &id, int serial, string reason){
    if(!aliases.empty()){
      auto it=aliases.end();
      if(model_aliases)it=aliases.find(id+"\t"+f+"\t"+reason);
      if(model_aliases && it==aliases.end())it=aliases.find(id+"\t*\t"+reason);
      if(it==aliases.end())it=aliases.find("*\t"+f+"\t"+reason);
      if(it==aliases.end())it=aliases.find("*\t*\t"+reason);
      if(it!=aliases.end())reason=it->second;
    }
    auto rule=rules.find(reason);
    if(rule==rules.end()){cerr<<"Unknown rule: "<<reason<<"\n";exit(5);}
    int t=rule->second;
    if(t<0 || t>4)exit(6);
    auto &c=classes[f];
    auto &b=c.tier[t];
    if(b.last!=serial){++b.models;b.last=serial;}
    auto &w=b.reasons[reason];
    if(w.last!=serial){
      if(!w.n)w.example=id;
      ++w.n;w.last=serial;
    }
    if(lo<0 || hi<=lo || hi>lengths[sequence]){
      if(t>0&&t<4)exit(7);
      return;
    }
    c.intervals.emplace_back(sequence,lo,hi,strand,t);
  }
  struct Sweep {
    int prev=-1;
    Pos left=0,right=0,end[2]={},tiles[2]={},regions=0;
    char strand=0;
    bool bound=false;
    void add(int seq,Pos lo,Pos hi,char d,Pos length,bool lower){
      if(prev!=seq)end[0]=end[1]=0;
      if(prev!=seq||lo!=left||hi!=right||strand!=d)++regions;
      for(int i=0;i<2;++i){
        Pos width=i?131072:2048;
        Pos stop=min((hi-1)/width+1,length/width);
        tiles[i]+=max(0LL,stop-max(lo/width,end[i]));
        end[i]=max(end[i],stop);
      }
      prev=seq;left=lo;right=hi;strand=d;bound|=lower;
    }
    void write(){cout<<"\t"<<regions<<"\t"<<tiles[0]<<"\t"<<tiles[1];}
  };
  void write(){
    for(auto &[f,c]:classes){
      Sweep exact[5],through[5];
      sort(c.intervals.begin(),c.intervals.end());
      for(auto [s,lo,hi,d,t]:c.intervals){
        exact[t].add(s,lo,hi,d,lengths[s],bounds[s]);
        if(t>0)for(int j=t;j<=3;++j)through[j].add(s,lo,hi,d,lengths[s],bounds[s]);
      }
      for(int t=0;t<5;++t){
        auto &b=c.tier[t];
        if(!b.models)continue;
        cout<<f<<"\t"<<t<<"\tcounts\t"<<b.models;
        exact[t].write();through[t].write();
        cout<<"\t"<<through[t].bound<<"\n";
        for(const auto &[k,r]:b.reasons)
          cout<<f<<"\t"<<t<<"\twhy\t"<<k<<"\t"<<r.n<<"\t"<<r.example<<"\n";
      }
    }
  }
};
