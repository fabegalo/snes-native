#include "host.hpp"
#include "aot.hpp"
#include <sfc/sfc.hpp>
#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>
#include <vector>
using namespace ares;
namespace fs = std::filesystem;

static std::vector<unsigned char> readFile(const fs::path& path, std::uintmax_t max) {
  if(!fs::is_regular_file(path) || fs::file_size(path)>max) throw std::runtime_error("Invalid input size: " + path.string());
  std::ifstream f(path, std::ios::binary);
  if(!f) throw std::runtime_error("Unreadable input: " + path.string());
  std::vector<unsigned char> b(std::istreambuf_iterator<char>(f), {});
  if(f.bad()) throw std::runtime_error("Input read failed");
  return b;
}
static std::string digest(const std::vector<unsigned char>& b) { return Hash::SHA256(b).digest().data(); }
namespace snn {
std::uint64_t cpu_retired=0, spc_retired=0;
bool blocked=false;
fs::path discovery;
static void capture(const char* prefix, const std::vector<unsigned char>& b) {
  auto file=discovery/(std::string(prefix)+"-"+digest(b)+".bin");
  if(fs::exists(file)) return;
  unsigned count=0; std::uintmax_t bytes=0;
  for(const auto& e:fs::directory_iterator(discovery)) if(e.is_regular_file()){++count;bytes+=e.file_size();}
  if(count>=200 || bytes+b.size()>1024ull*1024*1024) throw std::runtime_error("Discovery storage budget exhausted");
  std::ofstream f(file,std::ios::binary);
  f.write(reinterpret_cast<const char*>(b.data()),b.size());
  if(!f) throw std::runtime_error("Discovery write failed");
}
[[noreturn]] void missing(const char* name,std::uint32_t pc) {
  blocked=true;
  std::cerr<<"AOT_MISS cpu="<<name<<" pc=0x"<<std::hex<<pc<<std::dec<<"; session stopped; prepare offline again\n";
  try {
    using namespace SuperFamicom;
    if(!std::strcmp(name,"spc")) {
      std::vector<unsigned char> b(65536);
      for(unsigned i=0;i<b.size();++i)b[i]=dsp.apuram[i];
      capture("spc",b);
    } else if(!std::strcmp(name,"cpu")) {
      unsigned a=pc;
      if(!(a&0x40e000))a=0x7e0000|(a&0x1fff);
      if(a>=0x7e0000 && a<=0x7fffff){
        std::vector<unsigned char>b(131072);
        for(unsigned i=0;i<b.size();++i)b[i]=cpu.wram[i];
        capture("cpu",b);
      }
    }
  } catch(const std::exception& e){std::cerr<<e.what()<<'\n';}
  // Do not unwind through a cooperative hardware thread's separate stack.
  for(;;)SuperFamicom::scheduler.exit(Event::Shutdown);
}
}

struct Session : ares::Platform {
  snn::Host host;
  Node::System node;
  VFS::Pak systemPak=std::make_shared<vfs::directory>();
  VFS::Pak cartPak=std::make_shared<vfs::directory>();
  std::vector<Node::Audio::Stream> streams;
  std::vector<short> pcm;
  fs::path prepared,state;
  std::string loadedSaveHash,saveHash;
  unsigned resets=0;
  std::uint64_t pressedPolls=0;
  struct Press{unsigned first,last;std::string name;};
  std::vector<Press> inputScript;

  explicit Session(bool headless):host(headless){}
  ~Session(){if(node)node->unload();ares::platform=nullptr;}
  auto pak(Node::Object n)->VFS::Pak override {return n->name()=="Super Famicom Cartridge"?cartPak:systemPak;}
  void attach(Node::Object n) override {
    if(auto s=n->cast<Node::Audio::Stream>()){s->setResamplerFrequency(48000);streams.push_back(s);}
  }
  void video(Node::Video::Screen,const u32* d,u32 p,u32 w,u32 h) override {host.video(d,p,w,h);}
  void audio(Node::Audio::Stream) override {
    if(streams.empty())return;
    for(;;){
      for(auto& s:streams)if(!s->pending())return;
      double mix[2]={};
      for(auto& s:streams){double v[8]={};auto c=s->read(v);mix[0]+=v[0];mix[1]+=v[c>1?1:0];}
      short l=short(std::clamp(mix[0]*32767.,-32768.,32767.));
      short r=short(std::clamp(mix[1]*32767.,-32768.,32767.));
      host.audio(l,r);
      if(pcm.size()<960000){pcm.push_back(l);pcm.push_back(r);}
    }
  }
  void input(Node::Input::Input n) override {
    if(auto b=n->cast<Node::Input::Button>()){
      bool value=host.button(n->name().data());
      for(const auto& p:inputScript)if(host.frames>=p.first && host.frames<p.last && p.name==n->name().data())value=true;
      if(value)++pressedPolls;
      b->setValue(value);
    }
  }
  void loadInput(const fs::path& file){
    auto bytes=readFile(file,1024*1024);
    std::istringstream in(std::string(bytes.begin(),bytes.end()));
    const std::set<std::string> names={"Up","Down","Left","Right","A","B","X","Y","L","R","Select","Start","Reset"};
    std::string line;
    while(std::getline(in,line)){
      if(line.find_first_not_of(" \r\t")==std::string::npos)continue;
      Press p;std::string extra;std::istringstream row(line);
      if(!(row>>p.first>>p.last>>p.name)||(row>>extra)||p.first>=p.last||p.last>36000||!names.contains(p.name)||inputScript.size()>=10000)
        throw std::runtime_error("Invalid controller input recording");
      inputScript.push_back(p);
    }
  }
  void start(const fs::path& file,const fs::path& firmware){
    auto rom=readFile(file,8*1024*1024+512);
    if(rom.size()%32768==512)rom.erase(rom.begin(),rom.begin()+512);
    if(digest(rom)!=snn::rom_sha256())throw std::runtime_error("ROM hash differs from native module");
    auto ipl=readFile(firmware,64);
    if(ipl.size()!=64 || digest(ipl)!=snn::ipl_sha256())throw std::runtime_error("IPL hash differs from native module");
    auto boards=readFile(prepared/"boards.bml",65536);
    if(digest(boards)!=snn::boards_sha256())throw std::runtime_error("Board contract hash differs from native module");
    systemPak->append("ipl.rom",std::span<const u8>(ipl));
    systemPak->append("boards.bml",std::span<const u8>(boards));
    cartPak->setAttribute("title","User cartridge");
    cartPak->setAttribute("region",snn::region());
    cartPak->setAttribute("board",snn::board());
    cartPak->append("program.rom",std::span<const u8>(rom));
    if(auto size=snn::save_size()){
      std::vector<unsigned char> b(size,0xff);
      if(snn::persistent_save() && fs::exists(state/"save.ram")){
        b=readFile(state/"save.ram",size);
        if(b.size()!=size)throw std::runtime_error("SRAM length differs from cartridge");
      }
      loadedSaveHash=digest(b);
      cartPak->append("save.ram",std::span<const u8>(b));
    }
    ares::platform=this;
    SuperFamicom::option("Pixel Accuracy","true");
    if(!SuperFamicom::load(node,std::string(snn::region())=="PAL"?"[Nintendo] Super Famicom (PAL)":"[Nintendo] Super Famicom (NTSC)"))
      throw std::runtime_error("Super Famicom hardware load failed");
    auto slot=node->find<Node::Port>("Cartridge Slot");
    if(!slot)throw std::runtime_error("Cartridge slot missing");
    slot->allocate();slot->connect();
    auto& c=SuperFamicom::cartridge;
    if(!c.rom || c.rom.size()!=rom.size() || c.has.SA1 || c.has.SuperFX || c.has.ICD || c.has.MCC || c.has.NECDSP || c.has.HitachiDSP || c.has.ARMDSP)
      throw std::runtime_error("Unexpected or unsupported cartridge hardware");
    auto pad=node->find<Node::Port>("Controller Port 1");
    if(!pad)throw std::runtime_error("Controller port missing");
    pad->allocate("Gamepad");pad->connect();
    node->power(false);
  }
  void save(){
    using namespace SuperFamicom;
    if(!snn::persistent_save())return;
    if(auto size=snn::save_size()){
      if(cartridge.ram.size()!=size)throw std::runtime_error("Runtime SRAM length mismatch");
      std::vector<unsigned char>b(size);
      for(unsigned i=0;i<size;++i)b[i]=cartridge.ram.read(i);
      saveHash=digest(b);
      auto tmp=state/"save.ram.tmp";
      {std::ofstream f(tmp,std::ios::binary);f.write(reinterpret_cast<const char*>(b.data()),b.size());f.close();if(!f)throw std::runtime_error("SRAM write failed");}
      snn::replaceFile(tmp,state/"save.ram");
    }
  }
  void diagnostics(){
    if(!host.pixels.empty()){
      std::ofstream f(prepared/"last-frame.ppm",std::ios::binary);
      f<<"P6\n"<<host.width<<' '<<host.height<<"\n255\n";
      for(auto p:host.pixels){char b[3]={char(p>>16),char(p>>8),char(p)};f.write(b,3);}
      if(!f)throw std::runtime_error("Frame capture write failed");
    }
    std::ofstream f(prepared/"last-audio.wav",std::ios::binary);
    auto w=[&](unsigned v,unsigned bytes){for(unsigned i=0;i<bytes;++i)f.put(char(v>>(i*8)));};
    f.write("RIFF",4);w(36+pcm.size()*2,4);f.write("WAVEfmt ",8);w(16,4);w(1,2);w(2,2);
    w(48000,4);w(192000,4);w(4,2);w(16,2);f.write("data",4);w(pcm.size()*2,4);
    for(auto v:pcm)w(static_cast<unsigned short>(v),2);
    if(!f)throw std::runtime_error("Audio capture write failed");
  }
};

static int run(int argc,char** argv){
  try{
    if(argc<6)throw std::runtime_error("usage: snn-machine ROM IPL prepared discovery state [--headless --frames N] [--input-script file]");
    bool headless=false;unsigned limit=0;fs::path input;
    for(int i=6;i<argc;++i){
      std::string arg=argv[i];
      if(arg=="--headless")headless=true;
      else if(arg=="--input-script" && i+1<argc)input=fs::u8path(argv[++i]);
      else if(arg=="--frames" && i+1<argc){std::string v=argv[++i];size_t used;auto n=std::stoul(v,&used);if(used!=v.size()||n<1||n>36000)throw std::runtime_error("Frame limit must be 1..36000");limit=n;}
      else throw std::runtime_error("Unknown native session argument");
    }
    if(headless && !limit)throw std::runtime_error("Headless sessions require a frame limit");
    snn::discovery=fs::u8path(argv[4]);fs::create_directories(snn::discovery);
    Session s(headless);s.prepared=fs::u8path(argv[3]);s.state=fs::u8path(argv[5]);fs::create_directories(s.state);
    if(!input.empty())s.loadInput(input);
    s.start(fs::u8path(argv[1]),fs::u8path(argv[2]));
    auto start=std::chrono::steady_clock::now();
    while(!snn::blocked && s.host.poll() && (!limit||s.host.frames<limit))s.node->run();
    s.diagnostics();if(!snn::blocked)s.save();
    auto& h=s.host;
    std::ostringstream result;
    result<<"{\"contract\":"<<snn::contract_version<<",\"rom_sha256\":\""<<snn::rom_sha256()
          <<"\",\"blocked\":"<<(snn::blocked?"true":"false")<<",\"frames\":"<<h.frames
          <<",\"cpu_native\":"<<snn::cpu_retired<<",\"spc_native\":"<<snn::spc_retired
          <<",\"audio_samples\":"<<h.samples<<",\"nonzero_audio\":"<<h.nonzero_audio
          <<",\"input_polls\":"<<h.input_polls<<",\"pressed_polls\":"<<s.pressedPolls
          <<",\"sram_loaded_sha256\":\""<<s.loadedSaveHash<<"\",\"sram_sha256\":\""<<s.saveHash
          <<"\",\"elapsed_ms\":"<<std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count()<<"}\n";
    std::ofstream f(s.prepared/"session-result.json");f<<result.str();f.close();
    if(!f)throw std::runtime_error("Session result write failed");
    std::cout<<result.str();
    if(!h.error.empty())std::cerr<<h.error<<'\n';
    return snn::blocked?3:(!h.error.empty()?1:0);
  }catch(const std::exception& e){std::cerr<<"snes-native: "<<e.what()<<'\n';return 1;}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv){
  std::vector<std::string> values;std::vector<char*> pointers;
  for(int i=0;i<argc;++i){auto v=fs::path(argv[i]).u8string();values.emplace_back(v.begin(),v.end());}
  for(auto& s:values)pointers.push_back(s.data());return run(argc,pointers.data());
}
#else
int main(int argc,char** argv){return run(argc,argv);}
#endif
