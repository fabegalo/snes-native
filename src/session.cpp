#if __has_include(<native_achievements.hpp>)
#include <native_achievements.hpp>
#endif
#include "host.hpp"
#include "aot.hpp"
#include "native.hpp"
#include <sfc/sfc.hpp>
#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <map>
#include <set>
#include <sstream>
#include <vector>
using namespace ares;
namespace fs = std::filesystem;

static fs::path hostPath(const fs::path& path){
#ifdef _WIN32
  auto native=fs::absolute(path).native();
  if(native.starts_with(L"\\\\?\\"))return path;
  if(native.starts_with(L"\\\\"))return fs::path(L"\\\\?\\UNC\\"+native.substr(2));
  return fs::path(L"\\\\?\\"+native);
#else
  return path;
#endif
}

static std::vector<unsigned char> readFile(const fs::path& path, std::uintmax_t max) {
  if(!fs::is_regular_file(path) || fs::file_size(path)>max) throw std::runtime_error("Invalid input size: " + path.string());
  std::ifstream f(hostPath(path), std::ios::binary);
  if(!f) throw std::runtime_error("Unreadable input: " + path.string());
  std::vector<unsigned char> b(std::istreambuf_iterator<char>(f), {});
  if(f.bad()) throw std::runtime_error("Input read failed");
  return b;
}
static std::string digest(const std::vector<unsigned char>& b) { return Hash::SHA256(b).digest().data(); }
namespace snn {
std::uint64_t cpu_retired=0, spc_retired=0, gb_retired=0, dsp_retired=0, gsu_retired=0, sa1_retired=0;
CodeAddress gsu_origin;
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
    } else if(!std::strcmp(name,"cpu") || !std::strcmp(name,"sm83") || !std::strcmp(name,"gsu") || !std::strcmp(name,"sa1")) {
      auto address=!std::strcmp(name,"cpu")?snn::cpu_address(pc):!std::strcmp(name,"gsu")?snn::gsu_origin:
                   !std::strcmp(name,"sa1")?snn::sa1_address(pc):snn::gb_address(pc);
      const std::set<unsigned> writable={snn::WRAM,snn::CartRAM,snn::DownloadRAM,snn::BSMemory,snn::SlotARAM,snn::SlotBRAM,snn::GBWRAM,snn::GBHRAM,snn::GBCartRAM,snn::GSUCache,snn::SA1IRAM};
      if(writable.contains(address.kind)){
        auto bytes=snn::memory_bytes(address.kind);
        auto base=address.offset & ~65535u;
        if(base<bytes.size()){
          auto size=std::min<std::size_t>(65536,bytes.size()-base);
          std::vector<unsigned char>b(bytes.begin()+base,bytes.begin()+base+size);
          std::ostringstream prefix;
          prefix<<"memory-"<<address.kind<<'-'<<std::hex<<std::setw(8)<<std::setfill('0')<<base;
          capture(prefix.str().c_str(),b);
        }
      }
    }
  } catch(const std::exception& e){std::cerr<<e.what()<<'\n';}
  // Do not unwind through a cooperative hardware thread's separate stack.
  for(;;)SuperFamicom::scheduler.exit(Event::Shutdown);
}
}

struct Session : ares::Platform {
#if __has_include(<native_achievements.hpp>)
  native_ra::Session achievements;
  void achievementFrame(){
    using namespace SuperFamicom;
    static_assert(sizeof(cpu.wram)==0x20000);
    WritableMemory* save=&cartridge.ram;
    if(cartridge.has.SA1)save=&sa1.bwram;
    if(cartridge.has.SuperFX)save=&superfx.ram;
    achievements.frame({reinterpret_cast<const std::uint8_t*>(cpu.wram),0x20000,
                        reinterpret_cast<const std::uint8_t*>(save->data()),static_cast<std::uint32_t>(save->size())});
  }
#endif
  snn::Host host;
  Node::System node;
  VFS::Pak systemPak=std::make_shared<vfs::directory>();
  VFS::Pak cartPak=std::make_shared<vfs::directory>();
  std::map<std::string,VFS::Pak> mediaPak;
  std::map<std::string,fs::path> mediaPaths;
  std::vector<Node::Audio::Stream> streams;
  std::vector<short> pcm;
  fs::path prepared,state,mediaState;
  std::string loadedSaveHash,saveHash;
  unsigned resets=0;
  std::uint64_t pressedPolls=0;
  struct Press{unsigned first,last;std::string name;};
  std::vector<Press> inputScript;

  explicit Session(bool headless):host(headless){}
  ~Session(){if(node)node->unload();ares::platform=nullptr;}
  auto pak(Node::Object n)->VFS::Pak override {
    if(n->name()=="Super Famicom Cartridge")return cartPak;
    if(n->name()=="Game Boy Cartridge")return mediaPak.at("gb-rom");
    if(n->name()=="BS Memory Cartridge")return mediaPak.at(mediaPak.contains("bs-flash")?"bs-flash":"bs-memory");
    if(n->name()=="Sufami Turbo Cartridge")return mediaPak.at(Node::parent(n)->name()=="Sufami Turbo Slot A"?"slot-a":"slot-b");
    return systemPak;
  }

  fs::path mediaDirectory(const std::string& role) const {
    std::string identity=snn::media_sha256(role.c_str());
    if(role=="bs-flash")identity+="-"+std::string(snn::media_sha256("bs-flash-info"));
    return mediaState/identity;
  }
  std::vector<unsigned char> persistent(const fs::path& file,unsigned size,std::vector<unsigned char> initial={}){
    if(initial.empty())initial.resize(size,0xff);
    if(fs::exists(file)){
      initial=readFile(file,size);
      if(initial.size()!=size)throw std::runtime_error("Persistent media length differs from cartridge");
    }
    return initial;
  }

  std::vector<unsigned char> mediaData(const std::string& role){
    unsigned offset=snn::media_offset(role.c_str()),size=snn::media_size(role.c_str());
    auto data=readFile(mediaPaths.at(role),std::uintmax_t(size)+offset);
    if(data.size()!=std::uintmax_t(size)+offset || digest(data)!=snn::media_source_sha256(role.c_str()))
      throw std::runtime_error("Secondary source hash differs from native module: "+role);
    data.erase(data.begin(),data.begin()+offset);
    if(digest(data)!=snn::media_sha256(role.c_str()))throw std::runtime_error("Secondary payload hash differs from native module: "+role);
    return data;
  }
  void loadMedia(){
    const std::set<std::string> roles={"gb-rom","gb-boot","slot-a","slot-b","bs-memory","bs-flash","bs-flash-info","dsp-firmware"};
    for(const auto& [role,path]:mediaPaths)if(!roles.contains(role))throw std::runtime_error("Unknown media role");
    for(const auto& role:roles){
      bool expected=snn::media_sha256(role.c_str())[0];
      if(expected!=mediaPaths.contains(role))throw std::runtime_error("Secondary media differs from native module: "+role);
    }
    for(const auto& role:roles){
      if(!mediaPaths.contains(role) || role=="bs-flash-info")continue;
      unsigned size=snn::media_size(role.c_str());
      auto data=mediaData(role);
      if(role=="gb-boot"){
        cartPak->append("sm83.boot.rom",std::span<const u8>(data));
        continue;
      }
      if(role=="dsp-firmware"){  // uPD7725: 2048 24-bit program words, then 1024 16-bit data words
        cartPak->append("upd7725.program.rom",std::span<const u8>(data.data(),6144));
        cartPak->append("upd7725.data.rom",std::span<const u8>(data.data()+6144,2048));
        continue;
      }
      auto pak=std::make_shared<vfs::directory>();
      pak->setAttribute("title","User cartridge");
      if(role=="gb-rom")pak->setAttribute("board",snn::gb_mapper());
      if(role=="bs-flash"){
        data=persistent(mediaDirectory(role)/"program.flash",size,std::move(data));
        pak->append("program.flash",std::span<const u8>(data));
        auto metadata=mediaDirectory(role)/"flash.bml";
        auto initial=mediaData("bs-flash-info");
        auto bytes=fs::exists(metadata)?readFile(metadata,65536):initial;
        auto original=BML::unserialize(string_view(reinterpret_cast<const char*>(initial.data()),initial.size()));
        auto current=BML::unserialize(string_view(reinterpret_cast<const char*>(bytes.data()),bytes.size()));
        for(const char* field:{"flash/vendor","flash/device","flash/serial"})
          if(original[field].natural()!=current[field].natural())throw std::runtime_error("Saved BS flash chip identity changed");
        pak->append("flash.bml",std::span<const u8>(bytes));
      }else pak->append("program.rom",std::span<const u8>(data));
      if(unsigned ram=snn::media_ram_size(role.c_str());ram && role!="bs-flash"){
        auto bytes=snn::media_battery(role.c_str())?persistent(mediaDirectory(role)/"save.ram",ram):std::vector<unsigned char>(ram,0xff);
        pak->append("save.ram",std::span<const u8>(bytes));
      }
      mediaPak.emplace(role,pak);
    }
  }
  void attach(Node::Object n) override {
    if(auto s=n->cast<Node::Audio::Stream>()){s->setResamplerFrequency(48000);streams.push_back(s);}
  }
  std::chrono::steady_clock::time_point lastFrame;
  std::vector<std::int64_t> intervals;
  void video(Node::Video::Screen,const u32* d,u32 p,u32 w,u32 h) override {
    host.video(d,p,w,h);
    if(host.measureTiming){
      auto now=std::chrono::steady_clock::now();
      if(host.frames>1)intervals.push_back(std::chrono::duration_cast<std::chrono::microseconds>(now-lastFrame).count());
      lastFrame=now;
    }
  }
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
  // One "Button Key" pair per line, e.g. "Start Return"; unlisted buttons keep their defaults.
  void loadControls(const fs::path& file){
    auto bytes=readFile(file,64*1024);
    std::istringstream in(std::string(bytes.begin(),bytes.end()));
    const std::set<std::string> names={"Up","Down","Left","Right","A","B","X","Y","L","R","Select","Start","Reset"};
    std::string line;
    while(std::getline(in,line)){
      if(line.find_first_not_of(" \r\t")==std::string::npos)continue;
      std::string button,key,extra;std::istringstream row(line);
      if(!(row>>button>>key)||(row>>extra)||!names.contains(button))throw std::runtime_error("Invalid controls file");
      host.bind(button,key);
    }
  }
  void start(const fs::path& file,const fs::path& firmware,bool interactive){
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
    if(std::string(snn::profile())=="bsx")cartPak->append("download.ram",524288);
    if(std::string(snn::profile())=="sa1")cartPak->append("internal.ram",2048);  // volatile; the SA-1 clears it at power
    if(std::string(snn::profile())=="sgb2")cartPak->setAttribute("oscillator","20971520");
    // Pinned ares assigns GSU boards a 21.44 MHz oscillator; MARIO Chip 1 clocking is unqualified.
    if(std::string(snn::profile())=="superfx")cartPak->setAttribute("oscillator","21440000");
    loadMedia();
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
    std::string profile=snn::profile();
    bool sgb=profile=="sgb1" || profile=="sgb2",bsx=profile=="bsx",sufami=profile=="sufami-turbo",dsp=profile=="necdsp",gsu=profile=="superfx",sa1=profile=="sa1";
    auto& program=bsx?SuperFamicom::mcc.rom:gsu?SuperFamicom::superfx.rom:sa1?SuperFamicom::sa1.rom:c.rom;
    if(!program || program.size()!=rom.size() || bool(c.has.SA1)!=sa1 || (sa1 && SuperFamicom::sa1.iram.size()!=2048) || bool(c.has.SuperFX)!=gsu || (gsu && SuperFamicom::superfx.ram.size()!=snn::save_size()) || bool(c.has.NECDSP)!=dsp || (dsp && SuperFamicom::necdsp.revision!=SuperFamicom::NECDSP::Revision::uPD7725) || c.has.HitachiDSP || c.has.ARMDSP || bool(c.has.ICD)!=sgb || bool(c.has.MCC)!=bsx || bool(c.has.SufamiTurboSlotA)!=sufami)
      throw std::runtime_error("Unexpected or unsupported cartridge hardware");
    if(sgb){
      auto slot=SuperFamicom::icd.node->find<Node::Port>("Cartridge Slot");
      if(!slot)throw std::runtime_error("Game Boy cartridge slot missing");
      slot->allocate();slot->connect();
    }
    for(const auto& [role,pak]:mediaPak){
      if(role=="gb-rom")continue;
      const char* name=role=="slot-a"?"Sufami Turbo Slot A":role=="slot-b"?"Sufami Turbo Slot B":"BS Memory Slot";
      auto port=c.node->find<Node::Port>(name);
      if(!port)throw std::runtime_error("Requested cartridge slot missing");
      port->allocate();port->connect();
    }
    if(bsx){
      auto port=node->find<Node::Port>("Expansion Port");
      if(!port || !port->allocate("Satellaview"))throw std::runtime_error("Satellaview expansion missing");
      port->connect();
    }
    auto pad=node->find<Node::Port>("Controller Port 1");
    if(!pad)throw std::runtime_error("Controller port missing");
    pad->allocate("Gamepad");pad->connect();
    node->power(false);
#if __has_include(<native_achievements.hpp>)
    if(interactive && !sgb && !bsx && !sufami)
      achievements.start(native_ra::Console::Snes,"cartridge.sfc",rom.data(),rom.size());
#else
    (void)interactive;
#endif
  }
  std::vector<unsigned char> pakBytes(VFS::Pak pak,const char* name,unsigned size){
    auto file=pak->read(name);
    if(!file || file->size()!=size)throw std::runtime_error("Runtime persistent media length mismatch");
    std::vector<unsigned char> bytes(size);file->read(bytes.data(),bytes.size());return bytes;
  }
  void atomicSave(const fs::path& file,const std::vector<unsigned char>& b){
    fs::create_directories(file.parent_path());
    auto tmp=file;tmp+=".tmp";
    {std::ofstream f(tmp,std::ios::binary);f.write(reinterpret_cast<const char*>(b.data()),b.size());f.close();if(!f)throw std::runtime_error("Persistent media write failed");}
    snn::replaceFile(tmp,file);
  }
  // Battery memory behaves like the cartridge's: what the running machine last wrote survives a
  // window close, an AOT stop or a host crash. Only bytes produced by a successfully started
  // machine are written, never a placeholder from a failed load.
  std::map<fs::path,std::vector<unsigned char>> persisted;
  void persist(const fs::path& file,std::vector<unsigned char> bytes,bool force){
    auto known=persisted.find(file);
    if(!force && known!=persisted.end() && known->second==bytes)return;
    atomicSave(file,bytes);persisted[file]=std::move(bytes);
  }
  void save(bool force=true){
    if(snn::persistent_save() && snn::save_size()){
      auto bytes=pakBytes(cartPak,"save.ram",snn::save_size());saveHash=digest(bytes);persist(state/"save.ram",std::move(bytes),force);
    }
    for(const auto& [role,pak]:mediaPak){
      if(!snn::media_battery(role.c_str()))continue;
      if(role=="bs-flash"){
        persist(mediaDirectory(role)/"program.flash",pakBytes(pak,"program.flash",snn::media_size(role.c_str())),force);
        auto file=pak->read("flash.bml");
        if(!file || file->size()>65536)throw std::runtime_error("Invalid flash metadata size");
        persist(mediaDirectory(role)/"flash.bml",pakBytes(pak,"flash.bml",file->size()),force);
      }else if(unsigned size=snn::media_ram_size(role.c_str()))persist(mediaDirectory(role)/"save.ram",pakBytes(pak,"save.ram",size),force);
    }
  }
  // Copies the live cartridge memories into their paks (ares System::save) and writes changes.
  void flush(){node->save();save(false);}
  std::set<std::uint64_t> captureFrames;  // optional diagnostic: also keep these frames, bounded to 64
  void writeFrame(const fs::path& file){
    std::ofstream f(file,std::ios::binary);
    f<<"P6\n"<<host.width<<' '<<host.height<<"\n255\n";
    for(auto p:host.pixels){char b[3]={char(p>>16),char(p>>8),char(p)};f.write(b,3);}
    if(!f)throw std::runtime_error("Frame capture write failed");
  }
  void diagnostics(){
    if(!host.pixels.empty())writeFrame(prepared/"last-frame.ppm");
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
    if(argc==2 && std::string(argv[1])=="--version"){std::cout<<"snes-native "<<SNN_VERSION<<'\n';return 0;}
    if(argc<6)throw std::runtime_error("usage: snn-machine ROM IPL prepared discovery state [--headless --frames N] [--input-script file] [--controls file] [--deterministic-entropy]");
    bool headless=false,timing=false;unsigned limit=0;fs::path input,controls,mediaState;std::set<std::uint64_t> captures;
    std::map<std::string,fs::path> media;
    for(int i=6;i<argc;++i){
      std::string arg=argv[i];
      if(arg=="--headless")headless=true;
      else if(arg=="--timing")timing=true;
      else if(arg=="--deterministic-entropy")SuperFamicom::option("Deterministic Entropy","true");  // ares seeds power-on RAM/register noise with 0 instead of clock()
      else if(arg=="--media-state-dir" && i+1<argc)mediaState=hostPath(fs::u8path(argv[++i]));
      else if(arg=="--media" && i+2<argc){std::string role=argv[++i];if(!media.emplace(role,hostPath(fs::u8path(argv[++i]))).second)throw std::runtime_error("Duplicate media role");}
      else if(arg=="--input-script" && i+1<argc)input=fs::u8path(argv[++i]);
      else if(arg=="--controls" && i+1<argc)controls=fs::u8path(argv[++i]);
      else if(arg=="--capture-frame" && i+1<argc){std::string v=argv[++i];size_t used;auto n=std::stoul(v,&used);if(used!=v.size()||n<1||n>36000||captures.size()>=64)throw std::runtime_error("Capture frames must be 1..36000, at most 64");captures.insert(n);}
      else if(arg=="--frames" && i+1<argc){std::string v=argv[++i];size_t used;auto n=std::stoul(v,&used);if(used!=v.size()||n<1||n>36000)throw std::runtime_error("Frame limit must be 1..36000");limit=n;}
      else throw std::runtime_error("Unknown native session argument");
    }
    if(headless && !limit)throw std::runtime_error("Headless sessions require a frame limit");
    if(timing && !limit)throw std::runtime_error("--timing requires --frames");
    snn::discovery=hostPath(fs::u8path(argv[4]));fs::create_directories(snn::discovery);
    Session s(headless);s.prepared=hostPath(fs::u8path(argv[3]));s.state=hostPath(fs::u8path(argv[5]));fs::create_directories(s.state);
    s.mediaState=mediaState.empty()?s.state/"media":mediaState;s.mediaPaths=std::move(media);
    if(!input.empty())s.loadInput(input);
    if(!controls.empty())s.loadControls(controls);
    s.captureFrames=std::move(captures);
    s.host.measureTiming=timing;
    if(timing)s.intervals.reserve(limit);
    s.start(fs::u8path(argv[1]),fs::u8path(argv[2]),!headless && !limit && input.empty());
    auto start=std::chrono::steady_clock::now();
    s.flush();  // seeds the change tracker with the loaded memories; writes a fresh cartridge's initial RAM
    std::uint64_t flushed=s.host.frames;
    while(!snn::blocked && s.host.poll() && (!limit||s.host.frames<limit)){
      s.node->run();
#if __has_include(<native_achievements.hpp>)
      if(!snn::blocked)s.achievementFrame();
#endif
      if(s.captureFrames.contains(s.host.frames) && !s.host.pixels.empty())s.writeFrame(s.prepared/("frame-"+std::to_string(s.host.frames)+".ppm"));
      if(s.host.frames-flushed>=120 && !snn::blocked){s.flush();flushed=s.host.frames;}  // about every two seconds
    }
    // An AOT stop halts the machine before the unprepared instruction; the battery memory holds
    // what the cartridge wrote until then, as after a power-off.
    s.diagnostics();s.node->unload();s.node={};s.save();
    auto& h=s.host;
    std::ostringstream result;
    result<<"{\"contract\":"<<snn::contract_version<<",\"version\":\""<<SNN_VERSION<<"\",\"rom_sha256\":\""<<snn::rom_sha256()
          <<"\",\"blocked\":"<<(snn::blocked?"true":"false")<<",\"frames\":"<<h.frames
          <<",\"cpu_native\":"<<snn::cpu_retired<<",\"spc_native\":"<<snn::spc_retired<<",\"gb_native\":"<<snn::gb_retired<<",\"dsp_native\":"<<snn::dsp_retired<<",\"gsu_native\":"<<snn::gsu_retired<<",\"sa1_native\":"<<snn::sa1_retired
          <<",\"profile\":\""<<snn::profile()<<'"'
          <<",\"audio_samples\":"<<h.samples<<",\"nonzero_audio\":"<<h.nonzero_audio
          <<",\"input_polls\":"<<h.input_polls<<",\"pressed_polls\":"<<s.pressedPolls
          <<",\"sram_loaded_sha256\":\""<<s.loadedSaveHash<<"\",\"sram_sha256\":\""<<s.saveHash
          <<"\",\"elapsed_ms\":"<<std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();
    if(timing){
      auto& times=s.intervals;
      std::sort(times.begin(),times.end());
      result<<",\"frame_intervals\":"<<times.size();
      if(!times.empty()){
        auto percentile=[&](size_t p){return times[(times.size()*p-1)/100];};
        result<<",\"frame_p50_us\":"<<percentile(50)<<",\"frame_p95_us\":"<<percentile(95)
              <<",\"frame_max_us\":"<<times.back();
      }
#ifdef _WIN32
      if(!headless)result<<",\"waveout_queue_drains\":"<<h.audioQueueDrains;
#endif
    }
    result<<"}\n";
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
