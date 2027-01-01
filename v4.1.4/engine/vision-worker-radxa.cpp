#include <unistd.h>
#include <cerrno>
#include <sstream>
#include <vip_lite.h>
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <opencv2/imgcodecs.hpp>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <arm_neon.h>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <string>
#include <iomanip>
#include <cstdio>
#include <cstdlib>
using Clock=std::chrono::steady_clock;
using Bytes=std::vector<unsigned char>;
static double ms(Clock::time_point a){return std::chrono::duration<double,std::milli>(Clock::now()-a).count();}
static void ck(vip_status_e s,const char* msg){if(s!=VIP_SUCCESS)throw std::runtime_error(std::string(msg)+": "+std::to_string(int(s)));}
#define CK(x) ck((x),#x)
static Bytes read(const char* p){std::ifstream f(p,std::ios::binary|std::ios::ate);if(!f)throw std::runtime_error(p); auto n=f.tellg();if(n<=0||n>64*1024*1024)throw std::runtime_error("bad tensor size");Bytes b(static_cast<size_t>(n));f.seekg(0);if(!f.read(reinterpret_cast<char*>(b.data()),n))throw std::runtime_error("tensor read failed");return b;}
struct Obj{float x,y,w,h,p; int cls;};
static float sig(float x){return 1.f/(1.f+std::exp(-x));}
static float iou(const Obj&a,const Obj&b){float w=std::max(0.f,std::min(a.x+a.w,b.x+b.w)-std::max(a.x,b.x)),h=std::max(0.f,std::min(a.y+a.h,b.y+b.h)-std::max(a.y,b.y));float z=w*h;return z/(a.w*a.h+b.w*b.h-z);}
static uint64_t hash(uint64_t h,const void* p,size_t n){auto b=static_cast<const unsigned char*>(p);while(n--){h^=*b++;h*=1099511628211ULL;}return h;}
struct Buf{vip_buffer v=nullptr;size_t bytes=0;};
struct Slot{Buf in;std::array<Buf,3> out;};
struct Stats{double fill=0,bind=0,submit=0,wait=0,invalidate=0,post=0,wall=0;std::vector<uint64_t> results;std::vector<double> latencies;};
enum class HeadLayout { planar, anchor_interleaved, cell_interleaved };
struct OutputHead {
 HeadLayout layout=HeadLayout::planar;
 vip_enum format=VIP_BUFFER_FORMAT_FP32;
 float scale=1;
 int zero=0;

 float read(const void* data, size_t index) const {
  if(format==VIP_BUFFER_FORMAT_FP32)return static_cast<const float*>(data)[index];
  int quantized=format==VIP_BUFFER_FORMAT_UINT8 ? static_cast<const uint8_t*>(data)[index]
                                              : static_cast<const int8_t*>(data)[index];
  return float(quantized-zero)*scale;
 }
};
struct Runner{
 vip_network net=nullptr;bool initialized=false,prepared=false,pending=false;
 std::array<Slot,2> slots;
 std::array<Bytes,2> fixtures;
 std::array<bool,2> dirty{{true,true}};
 unsigned batch=1;
 bool planar_input=false;
 std::string dump_prefix;
 std::array<unsigned,3> strides{};std::array<OutputHead,3> heads{};
 Runner()=default;
 ~Runner(){if(pending)vip_wait_network(net);if(prepared)vip_finish_network(net);if(net)vip_destroy_network(net);for(auto&s:slots){if(s.in.v)vip_destroy_buffer(s.in.v);for(auto&b:s.out)if(b.v)vip_destroy_buffer(b.v);}if(initialized)vip_destroy();}
 vip_buffer_create_params_t params(bool output,unsigned i){
  vip_buffer_create_params_t p{};auto q=output?vip_query_output:vip_query_input;
  CK(q(net,i,VIP_BUFFER_PROP_DATA_FORMAT,&p.data_format));
  CK(q(net,i,VIP_BUFFER_PROP_NUM_OF_DIMENSION,&p.num_of_dims));
  if(!p.num_of_dims||p.num_of_dims>6)throw std::runtime_error("unsupported tensor dimensions");
  CK(q(net,i,VIP_BUFFER_PROP_SIZES_OF_DIMENSION,p.sizes));
  CK(q(net,i,VIP_BUFFER_PROP_QUANT_FORMAT,&p.quant_format));
  if(p.quant_format==VIP_BUFFER_QUANTIZE_DYNAMIC_FIXED_POINT)CK(q(net,i,VIP_BUFFER_PROP_FIXED_POINT_POS,&p.quant_data.dfp.fixed_point_pos));
  if(p.quant_format==VIP_BUFFER_QUANTIZE_TF_ASYMM){CK(q(net,i,VIP_BUFFER_PROP_TF_SCALE,&p.quant_data.affine.scale));CK(q(net,i,VIP_BUFFER_PROP_TF_ZERO_POINT,&p.quant_data.affine.zeroPoint));}
  p.memory_type=VIP_BUFFER_MEMORY_TYPE_DEFAULT;return p;
 }
 size_t elements(const vip_buffer_create_params_t&p){size_t n=1;for(unsigned i=0;i<p.num_of_dims;i++){if(!p.sizes[i]||n>SIZE_MAX/p.sizes[i])throw std::runtime_error("invalid dimensions");n*=p.sizes[i];}return n;}
 void alloc(Buf&b,vip_buffer_create_params_t p){CK(vip_create_buffer(&p,sizeof(p),&b.v));b.bytes=vip_get_buffer_size(b.v);}
 void init(const char* model,const char* a,const char* b,unsigned count=1){
  batch=count;
  fixtures[0]=read(a);fixtures[1]=read(b);if(fixtures[0]==fixtures[1])throw std::runtime_error("use two distinct input tensors");
  CK(vip_init());initialized=true;CK(vip_create_network(model,0,VIP_CREATE_NETWORK_FROM_FILE,&net));
  vip_uint32_t ni=0,no=0;CK(vip_query_network(net,VIP_NETWORK_PROP_INPUT_COUNT,&ni));CK(vip_query_network(net,VIP_NETWORK_PROP_OUTPUT_COUNT,&no));
  if(ni!=1||no!=3)throw std::runtime_error("expected one input and three outputs");
  auto ip=params(false,0);if(ip.data_format!=VIP_BUFFER_FORMAT_UINT8||elements(ip)!=size_t(640)*640*3*batch||(batch>1&&(ip.num_of_dims!=4||ip.sizes[3]!=batch)))throw std::runtime_error("expected 640x640 RGB UINT8 input");
  planar_input=ip.num_of_dims==4 && ip.sizes[0]==640 && ip.sizes[1]==640 &&
               ip.sizes[2]==3 && ip.sizes[3]==1;
  if(planar_input && (ip.quant_format!=VIP_BUFFER_QUANTIZE_TF_ASYMM ||
     ip.quant_data.affine.zeroPoint!=0 || std::abs(ip.quant_data.affine.scale-0.0039216f)>1e-7f))
   throw std::runtime_error("unsupported planar input quantization");
  std::cerr<<"planar_input="<<planar_input<<"\n";
  for(auto&s:slots){alloc(s.in,ip);if(s.in.bytes!=fixtures[0].size()*batch||s.in.bytes!=fixtures[1].size()*batch)throw std::runtime_error("captured input bytes do not match allocated input");}
  for(unsigned i=0;i<3;i++){auto p=params(true,i);auto& head=heads[i];
   head.format=p.data_format;
   const bool fp32=p.data_format==VIP_BUFFER_FORMAT_FP32 && p.quant_format==VIP_BUFFER_QUANTIZE_NONE;
   const bool affine=(p.data_format==VIP_BUFFER_FORMAT_UINT8 || p.data_format==VIP_BUFFER_FORMAT_INT8)
       && p.quant_format==VIP_BUFFER_QUANTIZE_TF_ASYMM && std::isfinite(p.quant_data.affine.scale)
       && p.quant_data.affine.scale>0;
   if(!fp32 && !affine)throw std::runtime_error("unsupported output quantization");
   if(affine){head.scale=p.quant_data.affine.scale;head.zero=p.quant_data.affine.zeroPoint;}
   size_t n=elements(p)/batch;unsigned st=0;for(unsigned v:{8u,16u,32u})if(n==size_t(640/v)*(640/v)*3*85)st=v;
   if(!st||std::find(strides.begin(),strides.end(),st)!=strides.end())throw std::runtime_error("unexpected head sizes");
   unsigned g=640/st;
    const bool split=(p.num_of_dims==5 && p.sizes[3]==3 && p.sizes[4]==batch) || (batch==1 && p.num_of_dims==4 && p.sizes[3]==3);
    const bool flat=p.num_of_dims==4 && p.sizes[3]==batch;
    if((split||flat) && p.sizes[0]==g && p.sizes[1]==g && p.sizes[2]==(split?85u:255u))
        head.layout=HeadLayout::planar;
    else if((split||flat) && p.sizes[1]==g && p.sizes[2]==g && p.sizes[0]==(split?85u:255u))
        head.layout=split?HeadLayout::anchor_interleaved:HeadLayout::cell_interleaved;
    else throw std::runtime_error("unsupported output layout");
    std::cerr<<"head stride="<<st<<" format="<<p.data_format<<" scale="<<head.scale
             <<" zero="<<head.zero<<" layout="<<int(head.layout)<<"\n";
    strides[i]=st;
    for(auto&s:slots){
     alloc(s.out[i],p);
     if(s.out[i].bytes<n*batch*(fp32?sizeof(float):1))throw std::runtime_error("short output buffer");
    }
  }
  CK(vip_prepare_network(net));prepared=true;
 }
 void fill(int k,int fixture,Stats&t){fill_bytes(k,fixtures[fixture],t);}
 void fill_bytes(int k,const Bytes& bytes,Stats&t){auto a=Clock::now();auto&b=slots[k].in;void*p=vip_map_buffer(b.v);if(!p)throw std::runtime_error("map input failed");if(planar_input){
   constexpr size_t plane=640*640;
   auto* output=static_cast<uint8_t*>(p);
   const auto* input=bytes.data();
   for(size_t pixel=0;pixel<plane;pixel+=16){
    const uint8x16x3_t rgb=vld3q_u8(input+pixel*3);
    vst1q_u8(output+pixel,rgb.val[0]);
    vst1q_u8(output+plane+pixel,rgb.val[1]);
    vst1q_u8(output+2*plane+pixel,rgb.val[2]);
   }
  }else{
   std::memcpy(p,bytes.data(),b.bytes);
  }CK(vip_unmap_buffer(b.v));dirty[k]=true;t.fill+=ms(a);}
 void fill_planar(int k,const cv::Mat& bgr,int left,int top,
                  Stats& t,const Bytes* reference=nullptr){
  auto begin=Clock::now();
  constexpr size_t plane=640*640;
  auto& b=slots[k].in;

  if(!planar_input || b.bytes!=plane*3 ||
     bgr.type()!=CV_8UC3 || left<0 || top<0 ||
     left+bgr.cols>640 || top+bgr.rows>640)
   throw std::runtime_error("Invalid fused input geometry");

  auto* dst=static_cast<uint8_t*>(vip_map_buffer(b.v));
  if(!dst)throw std::runtime_error("Fused map failed");

  for(int c=0;c<3;++c){
   auto* d=dst+c*plane;
   std::memset(d,114,top*640);
   std::memset(d+(top+bgr.rows)*640,114,
               (640-top-bgr.rows)*640);
  }

  for(int y=0;y<bgr.rows;++y){
   const auto* src=bgr.ptr<uint8_t>(y);
   size_t row=size_t(top+y)*640;
   auto* r=dst+row;
   auto* g=r+plane;
   auto* bl=g+plane;

   for(auto* d:{r,g,bl}){
    std::memset(d,114,left);
    std::memset(d+left+bgr.cols,114,640-left-bgr.cols);
   }

   int x=0;
   for(;x+16<=bgr.cols;x+=16){
    const uint8x16x3_t v=vld3q_u8(src+x*3);
    vst1q_u8(r+left+x,v.val[2]);
    vst1q_u8(g+left+x,v.val[1]);
    vst1q_u8(bl+left+x,v.val[0]);
   }

   for(;x<bgr.cols;++x){
    r[left+x]=src[x*3+2];
    g[left+x]=src[x*3+1];
    bl[left+x]=src[x*3];
   }
  }

  bool exact=true;
  if(reference){
   exact=reference->size()==plane*3;
   if(exact){
    for(size_t i=0;i<plane && exact;++i)
     for(size_t c=0;c<3;++c)
      if(dst[c*plane+i]!=(*reference)[i*3+c]){
       exact=false;
       break;
      }
   }
  }

  CK(vip_unmap_buffer(b.v));
  dirty[k]=true;
  if(!exact)throw std::runtime_error("Fused planar mismatch");
  t.fill+=ms(begin);
 }
 void launch(int k,bool async,Stats&t){if(pending)throw std::runtime_error("attempt to rebind active network");auto a=Clock::now();auto&s=slots[k];if(dirty[k]){CK(vip_flush_buffer(s.in.v,VIP_BUFFER_OPER_TYPE_FLUSH));dirty[k]=false;}CK(vip_set_input(net,0,s.in.v));for(unsigned i=0;i<3;i++)CK(vip_set_output(net,i,s.out[i].v));t.bind+=ms(a);a=Clock::now();if(async){CK(vip_trigger_network(net));pending=true;t.submit+=ms(a);}else{CK(vip_run_network(net));t.wait+=ms(a);}}
 void finish(int k,Stats&t){auto a=Clock::now();if(pending){CK(vip_wait_network(net));pending=false;t.wait+=ms(a);}a=Clock::now();for(auto&b:slots[k].out)CK(vip_flush_buffer(b.v,VIP_BUFFER_OPER_TYPE_INVALIDATE));t.invalidate+=ms(a);}
 // V11/V14 observed FP32 interleaved anchor records, 85 floats each.
 // Decode all scales at the vendor thresholds; no rendering or disk I/O.
 uint64_t decode(int k,Stats&t,bool raw,unsigned member=0,std::vector<Obj>* objects=nullptr){auto a=Clock::now();uint64_t h=1469598103934665603ULL;std::vector<Obj> v;
  const float anchors[18]={10,13,16,30,33,23,30,61,62,45,59,119,116,90,156,198,373,326};
  for(unsigned st:{32u,16u,8u}){unsigned i=std::find(strides.begin(),strides.end(),st)-strides.begin();auto&b=slots[k].out[i];const void* data=vip_map_buffer(b.v);if(!data)throw std::runtime_error("map output failed");
   const auto& head=heads[i];
   unsigned grid=640/st,n=grid*grid,group=st==8?0:st==16?1:2;
   const size_t count=size_t(n)*3*85;
   const size_t bytes=count*(head.format==VIP_BUFFER_FORMAT_FP32?sizeof(float):1);
   data=static_cast<const uint8_t*>(data)+bytes*member;
   if(raw)h=hash(h,data,bytes);
   if(raw&&!dump_prefix.empty()){
    std::ofstream out(dump_prefix+"-s"+std::to_string(st)+".bin",std::ios::binary);
    out.write(static_cast<const char*>(data),bytes);
    if(!out)throw std::runtime_error("tensor evidence write");
   }
   for(unsigned y=0;y<grid;y++)for(unsigned x=0;x<grid;x++)for(unsigned an=0;an<3;an++){
    const size_t cell=y*grid+x;
    auto at=[&](unsigned c)->float {
     switch(head.layout){
      case HeadLayout::planar: return head.read(data,(size_t(an)*85+c)*n+cell);
      case HeadLayout::anchor_interleaved: return head.read(data,(size_t(an)*n+cell)*85+c);
      case HeadLayout::cell_interleaved: return head.read(data,cell*255+an*85+c);
     }
     throw std::runtime_error("invalid output layout");
    };
    if(at(4)<std::log(.4f/.6f))continue;
    int cls=0;float score=at(5);for(int c=1;c<80;c++)if(at(5+c)>score){score=at(5+c);cls=c;}
    float prob=sig(at(4))*sig(score);if(!(prob>=.4f))continue;
    float dx=sig(at(0)),dy=sig(at(1)),dw=sig(at(2)),dh=sig(at(3));
    float w=dw*dw*4*anchors[group*6+an*2],hh=dh*dh*4*anchors[group*6+an*2+1];
    v.push_back({(dx*2-.5f+x)*st-w*.5f,(dy*2-.5f+y)*st-hh*.5f,w,hh,prob,cls});
   }
   CK(vip_unmap_buffer(b.v));
  }
  std::stable_sort(v.begin(),v.end(),[](const Obj&a,const Obj&b){return a.p>b.p;});std::vector<Obj> keep;for(auto&o:v){bool yes=true;for(auto&p:keep)if(iou(o,p)>.45f){yes=false;break;}if(yes)keep.push_back(o);}
  if(!dump_prefix.empty()){std::ofstream out(dump_prefix+"-detections.tsv");out<<std::setprecision(9)<<"class\tconfidence\tx\ty\tw\th\n";for(auto&o:keep)out<<o.cls<<"\t"<<o.p<<"\t"<<o.x<<"\t"<<o.y<<"\t"<<o.w<<"\t"<<o.h<<"\n";if(!out)throw std::runtime_error("detection evidence write");}
  if(objects)*objects=keep;
  for(auto&o:keep){h=hash(h,&o.x,sizeof(float));h=hash(h,&o.y,sizeof(float));h=hash(h,&o.w,sizeof(float));h=hash(h,&o.h,sizeof(float));h=hash(h,&o.p,sizeof(float));h=hash(h,&o.cls,sizeof(int));}
  t.post+=ms(a);return h;
 }

 void progress(const std::string& path,int count,double elapsed){
  std::ofstream p(path+".tmp");p<<count<<" "<<elapsed<<"\n";p.close();
  if(!p||std::rename((path+".tmp").c_str(),path.c_str()))throw std::runtime_error("progress write");
 }
 Stats run(int n,bool pipe,bool stream,bool raw,const std::string& ev="", double seconds=0,bool viponly=false){
  Stats t;Stats setup;fill(0,0,setup);fill(1,1,setup);
  // Resident input cache flush is a one-time operation, before timing.
  if(!stream){for(int k=0;k<2;k++){CK(vip_flush_buffer(slots[k].in.v,VIP_BUFFER_OPER_TYPE_FLUSH));dirty[k]=false;}}
  
  if(viponly && !stream && seconds==0){
   auto& slot=slots[0];
   CK(vip_set_input(net,0,slot.in.v));
   for(unsigned i=0;i<3;i++)
    CK(vip_set_output(net,i,slot.out[i].v));

   CK(vip_run_network(net));
   finish(0,setup);
   auto expected=decode(0,setup,false);

   auto begin=Clock::now();
   t.latencies.reserve(n);
   for(int i=0;i<n;i++){
    auto submit=Clock::now();
    CK(vip_run_network(net));
    t.latencies.push_back(ms(submit));
   }

   t.wall=ms(begin);
   t.wait=t.wall;

   vip_inference_profile_t prof{};
   auto prc=vip_query_network(
       net,VIP_NETWORK_PROP_PROFILING,&prof);

   std::cerr << "V17 PROFILE status=" << int(prc)
       << " inference_us=" << prof.inference_time
       << " total_cycles=" << prof.total_cycle
       << std::endl;

   vip_uint32_t pool=0;
   vip_uint8_t cores=0;

   auto mrc=vip_query_network(
       net,VIP_NETWORK_PROP_MEMORY_POOL_SIZE,&pool);

   auto crc=vip_query_network(
       net,VIP_NETWORK_PROP_CORE_COUNT,&cores);

   std::cerr << "V17 MEMORY pool_status=" << int(mrc)
       << " pool_bytes=" << pool
       << " core_status=" << int(crc)
       << " cores=" << unsigned(cores)
       << std::endl;


   finish(0,setup);
   if(decode(0,setup,false)!=expected)
    throw std::runtime_error("Tight-loop detection mismatch");

   t.results.resize(n,0);
   progress(ev+"/progress",n,t.wall);
   return t;
  }
  auto start=Clock::now();auto completed=start;double last=0;int done=0;

  auto more=[&](){return seconds>0?ms(start)<seconds*1000:done<n;};
  auto record=[&](int k){
   if(!ev.empty()&&raw)dump_prefix=ev+"/frame"+std::to_string(done);
   t.results.push_back(viponly?0:decode(k,t,raw));dump_prefix.clear();++done;
   t.latencies.push_back(ms(completed));
   completed=Clock::now();
   double e=ms(start);if(!ev.empty()&&!raw&&e-last>=1000){progress(ev+"/progress",done,e);last=e;}
  };
  if(!pipe){
   while(more()){int k=done%2;if(stream)fill(k,k,t);launch(k,false,t);if(!viponly)finish(k,t);record(k);}
  }else{
   int k=0;if(stream)fill(k,k,t);launch(k,true,t);
   while(true){
    int next=1-k;
    if(stream)fill(next,next,t);
    finish(k,t);
    bool next_ok=seconds>0?ms(start)<seconds*1000:done+1<n;
    if(next_ok)launch(next,true,t);
    record(k);if(!next_ok)break;k=next;
   }
  }
  t.wall=ms(start);
  if(!ev.empty()&&!raw)progress(ev+"/progress",done,t.wall);
  return t;
 }
};
static void print(const std::string& mode,const std::string& variant,const Stats&t){
 double n=t.results.size();if(!n)throw std::runtime_error("no completed frames");
 std::cout<<std::setprecision(10)<<mode<<" "<<variant<<" frames="<<n<<" FPS="<<n*1000/t.wall<<" wall_ms/frame="<<t.wall/n
 <<" fill="<<t.fill/n<<" flush_bind="<<t.bind/n<<" trigger="<<t.submit/n
 <<(variant=="pipeline"?" residual_wait=":" vip_run_network_ms=")<<t.wait/n
 <<" invalidate="<<t.invalidate/n<<" decode_nms="<<t.post/n<<"\n";
 auto latency=t.latencies;
 if(latency.size()!=t.results.size())throw std::runtime_error("missing completion timing samples");
 std::sort(latency.begin(),latency.end());
 const auto size=latency.size();
 std::cout<<"completed_wall_ms="<<t.wall<<" p50_ms="<<latency[(size+1)/2-1]
          <<" p99_ms="<<latency[(size*99+99)/100-1]<<"\n";
}

static int evaluate_corpus(const char* model,
                           const char* directory,
                           const char* output) {
 namespace fs=std::filesystem;

 std::vector<fs::path> inputs;

 for(const auto& entry:fs::directory_iterator(directory))
  if(entry.is_regular_file() &&
     entry.path().extension()==".bin")
   inputs.push_back(entry.path());

 std::sort(inputs.begin(),inputs.end());

 if(inputs.size()!=32 || !fs::is_directory(output))
  throw std::runtime_error("Expected 32 corpus inputs");

 auto first=inputs[0].string();
 auto second=inputs[1].string();

 Runner runner;
 runner.init(model,first.c_str(),second.c_str());

 std::ofstream metadata(fs::path(output)/"heads.tsv");

 metadata<<std::setprecision(10)
         <<"stride\tdtype\tscale\tzero\tlayout\n";

 for(unsigned i=0;i<3;i++){
  const auto& h=runner.heads[i];

  const char* dtype=
   h.format==VIP_BUFFER_FORMAT_FP32 ? "fp32" :
   h.format==VIP_BUFFER_FORMAT_UINT8 ? "uint8" : "int8";

  metadata<<runner.strides[i]<<"\t"<<dtype<<"\t"
          <<h.scale<<"\t"<<h.zero<<"\t"
          <<int(h.layout)<<"\n";
 }

 metadata.close();

 if(!metadata)
  throw std::runtime_error("Metadata write failed");

 std::ofstream log(fs::path(output)/"timings.tsv");

 log<<std::setprecision(10)
    <<"image\trepeat\tfill_ms\tbind_ms\trun_ms\tinvalidate_ms\n";

 Stats warmup;
 runner.fill(0,0,warmup);

 for(int r=0;r<3;r++){
  runner.launch(0,false,warmup);
  runner.finish(0,warmup);
 }

 for(const auto& input:inputs){
  runner.fixtures[0]=read(input.c_str());

  if(runner.fixtures[0].size()!=runner.slots[0].in.bytes)
   throw std::runtime_error("Unexpected tensor size");

  for(int r=0;r<5;r++){
   Stats t;

   runner.fill(0,0,t);
   runner.launch(0,false,t);
   runner.finish(0,t);

   log<<input.stem().string()<<"\t"<<r<<"\t"
      <<t.fill<<"\t"<<t.bind<<"\t"<<t.wait<<"\t"
      <<t.invalidate<<"\n";
  }

  Stats evidence;
  runner.dump_prefix=(fs::path(output)/input.stem()).string();

  runner.decode(0,evidence,true);
  runner.dump_prefix.clear();

  std::cout<<"Completed "<<input.filename()<<"\n";
 }

 log.close();

 if(!log)
  throw std::runtime_error("Timing evidence write failed");

 std::cout<<"Corpus images="<<inputs.size()<<"\n";
 return 0;
}

static int evaluate_batch(const char* model,const char* corpus,const char* output,
                          unsigned batch,unsigned dispatches,bool stream) {
 namespace fs=std::filesystem;
 if(batch<1||batch>4||dispatches<2||!fs::is_directory(output))
  throw std::runtime_error("invalid batch test arguments");
 std::vector<fs::path> paths;
 for(const auto& entry:fs::directory_iterator(corpus))
  if(entry.is_regular_file()&&entry.path().extension()==".bin")paths.push_back(entry.path());
 std::sort(paths.begin(),paths.end());
 if(paths.size()<2*batch)throw std::runtime_error("need two batches of distinct images");

 Runner runner;
 runner.init(model,paths[0].c_str(),paths[1].c_str(),batch);
 std::vector<Bytes> images;
 for(const auto& path:paths){
  auto bytes=read(path.c_str());
  if(bytes.size()!=640*640*3||std::find(images.begin(),images.end(),bytes)!=images.end())
   throw std::runtime_error("invalid or duplicate batch input");
  images.push_back(std::move(bytes));
 }
 std::vector<Bytes> groups;
 for(size_t start=0;start<images.size();start+=batch){
  Bytes group;
  group.reserve(size_t(batch)*640*640*3);
  for(unsigned member=0;member<batch;++member){
   const auto& bytes=images[(start+member)%images.size()];
   group.insert(group.end(),bytes.begin(),bytes.end());
  }
  groups.push_back(std::move(group));
 }
 auto load=[&](unsigned slot,size_t group,Stats& stats){
  runner.fill_bytes(slot,groups[group],stats);
 };
 Stats setup;
 std::vector<uint64_t> expected;
 for(size_t group=0;group<groups.size();++group){
  load(0,group,setup);
  runner.launch(0,false,setup);
  runner.finish(0,setup);
  for(unsigned member=0;member<batch;++member){
   const size_t image=group*batch+member;
   if(image>=images.size())break;
   runner.dump_prefix=(fs::path(output)/paths[image].stem()).string();
   expected.push_back(runner.decode(0,setup,false,member));
  }
 }
 runner.dump_prefix.clear();
 load(0,0,setup);
 if(!stream)load(1,1,setup);

 Stats timing;
 std::vector<double> intervals;
 intervals.reserve(dispatches);
 auto begin=Clock::now(), previous=begin;
 double report_at=5000;
 if(stream)runner.launch(0,true,timing);
 for(unsigned dispatch=0;dispatch<dispatches;++dispatch){
  const unsigned slot=dispatch%2,next=1-slot;
  if(stream){
   if(dispatch+1<dispatches)load(next,(dispatch+1)%groups.size(),timing);
   runner.finish(slot,timing);
   if(dispatch+1<dispatches)runner.launch(next,true,timing);
   const size_t group=dispatch%groups.size();
   for(unsigned member=0;member<batch;++member){
    const size_t image=(group*batch+member)%images.size();
    if(runner.decode(slot,timing,false,member)!=expected[image])
     throw std::runtime_error("timed batch detection mismatch");
   }
  }else{
   runner.launch(slot,false,timing);
  }
  const auto now=Clock::now();
  intervals.push_back(std::chrono::duration<double,std::milli>(now-previous).count());
  previous=now;
  const double elapsed=std::chrono::duration<double,std::milli>(now-begin).count();
  if(elapsed>=report_at){
   std::cerr<<"progress frames="<<uint64_t(dispatch+1)*batch<<" wall_ms="<<elapsed<<"\n";
   report_at+=5000;
  }
 }
 const double wall=ms(begin);
 if(!stream){
  for(unsigned slot=0;slot<2;++slot){
   runner.finish(slot,setup);
   for(unsigned member=0;member<batch;++member)
    if(runner.decode(slot,setup,false,member)!=expected[slot*batch+member])
     throw std::runtime_error("post-timing batch detection mismatch");
  }
 }
 std::sort(intervals.begin(),intervals.end());
 const auto completed=uint64_t(batch)*dispatches;
 std::cout<<std::setprecision(10)<<"batch_size="<<batch<<" dispatches="<<dispatches
          <<" frames="<<completed<<" FPS="<<completed*1000/wall<<" wall_ms="<<wall
          <<" batch_avg_ms="<<wall/dispatches<<" batch_p50_ms="<<intervals[(dispatches+1)/2-1]
          <<" batch_p99_ms="<<intervals[(uint64_t(dispatches)*99+99)/100-1]
          <<" mode="<<(stream?"stream-pipeline":"resident-vip-only")<<"\n";
 return 0;
}


struct JpegFrame {
 cv::Mat bgr,resized;
 Bytes rgb;
 int nw=0,nh=0,left=0,top=0;
};
struct JpegTimes {
 double jpeg=0,letterbox=0,render=0,encode=0;
};
static JpegFrame prepare_jpeg(const Bytes& compressed,JpegTimes& t,bool fused=false) {
 JpegFrame f;
 auto begin=Clock::now();
 f.bgr=cv::imdecode(compressed,cv::IMREAD_COLOR);
 if(f.bgr.empty())throw std::runtime_error("JPEG decode failed");
 t.jpeg+=ms(begin);
 begin=Clock::now();
 cv::Mat resized;
 const float scale=static_cast<float>(std::min(640.0/f.bgr.rows,640.0/f.bgr.cols));
 f.nw=int(scale*f.bgr.cols);f.nh=int(scale*f.bgr.rows);
 if(f.nw<1||f.nh<1||f.nw>640||f.nh>640)throw std::runtime_error("Invalid letterbox geometry");
 f.left=(640-f.nw)/2;f.top=(640-f.nh)/2;
 cv::resize(f.bgr,resized,cv::Size(f.nw,f.nh),0,0,cv::INTER_LINEAR);
 if(fused){
  f.resized=std::move(resized);
  t.letterbox+=ms(begin);
  return f;
 }
 f.resized=resized;
 f.rgb.assign(640*640*3,114);
 cv::Mat canvas(640,640,CV_8UC3,f.rgb.data());
 cv::Mat roi=canvas(cv::Rect(f.left,f.top,f.nw,f.nh));
 cv::cvtColor(resized,roi,cv::COLOR_BGR2RGB);
 t.letterbox+=ms(begin);
 return f;
}
static void write_bytes(const std::filesystem::path& path,const Bytes& bytes){
 std::ofstream f(path,std::ios::binary);f.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
 if(!f)throw std::runtime_error("Evidence write failed: "+path.string());
}
static Bytes render_jpeg(JpegFrame& f,const std::vector<Obj>& objects,JpegTimes& times){
 static const char* labels[]={"person","bicycle","car","motorcycle","airplane","bus","train","truck","boat","traffic light","fire hydrant","stop sign","parking meter","bench","bird","cat","dog","horse","sheep","cow","elephant","bear","zebra","giraffe","backpack","umbrella","handbag","tie","suitcase","frisbee","skis","snowboard","sports ball","kite","baseball bat","baseball glove","skateboard","surfboard","tennis racket","bottle","wine glass","cup","fork","knife","spoon","bowl","banana","apple","sandwich","orange","broccoli","carrot","hot dog","pizza","donut","cake","chair","couch","potted plant","bed","dining table","toilet","tv","laptop","mouse","remote","keyboard","cell phone","microwave","oven","toaster","sink","refrigerator","book","clock","vase","scissors","teddy bear","hair drier","toothbrush"};
 const auto begin=Clock::now();
 const float sx=float(f.bgr.cols)/f.nw,sy=float(f.bgr.rows)/f.nh;
 for(const auto& o:objects){
  int x0=std::clamp(int(std::lround((o.x-f.left)*sx)),0,f.bgr.cols-1);
  int y0=std::clamp(int(std::lround((o.y-f.top)*sy)),0,f.bgr.rows-1);
  int x1=std::clamp(int(std::lround((o.x+o.w-f.left)*sx)),0,f.bgr.cols-1);
  int y1=std::clamp(int(std::lround((o.y+o.h-f.top)*sy)),0,f.bgr.rows-1);
  if(x1<=x0||y1<=y0)continue;
  cv::rectangle(f.bgr,cv::Point(x0,y0),cv::Point(x1,y1),cv::Scalar(255,0,0),2);
  const std::string label=std::string(o.cls>=0&&o.cls<80?labels[o.cls]:"unknown")+" "+std::to_string(int(std::lround(100*o.p)))+"%";
  cv::putText(f.bgr,label,cv::Point(x0,std::max(14,y0-3)),cv::FONT_HERSHEY_SIMPLEX,.5,cv::Scalar(255,255,255),1,cv::LINE_AA);
 }
 times.render+=ms(begin);
 auto enc=Clock::now();Bytes encoded;
 if(!cv::imencode(".jpg",f.bgr,encoded,{cv::IMWRITE_JPEG_QUALITY,95}))throw std::runtime_error("JPEG encode failed");
 times.encode+=ms(enc);
 return encoded;
}
static int evaluate_jpeg(const char* model,const char* directory,const char* tensor_dir,const char* baseline_dir,const char* output,unsigned frames,bool pipe,bool render){
 namespace fs=std::filesystem;
 std::cout<<"OpenCV="<<CV_VERSION<<" threads="<<cv::getNumThreads()<<"\n";
 std::vector<fs::path> paths;
 for(const auto& entry:fs::directory_iterator(directory))if(entry.is_regular_file()&&entry.path().extension()==".jpg")paths.push_back(entry.path());
 std::sort(paths.begin(),paths.end());
 if(paths.size()!=32||frames<32||!fs::is_directory(output))throw std::runtime_error("JPEG corpus/argument mismatch");
 std::vector<Bytes> compressed;
 for(const auto& p:paths)compressed.push_back(read(p.c_str()));
 JpegTimes setup_jpeg;
 // Use freshly letterboxed bytes to initialize the existing verified input path.
 const fs::path out(output);
 auto fa=prepare_jpeg(compressed[0],setup_jpeg),fb=prepare_jpeg(compressed[1],setup_jpeg);
 write_bytes(out/"init-a.bin",fa.rgb);write_bytes(out/"init-b.bin",fb.rgb);
 Runner runner;runner.init(model,(out/"init-a.bin").c_str(),(out/"init-b.bin").c_str());
 std::vector<uint64_t> expected;unsigned tensors_equal=0,tsv_equal=0;
 std::ofstream evidence(out/"input-agreement.tsv");
 evidence<<"image\twidth\theight\trgb_exact\tdifferent_bytes\tmax_byte_error\tdetection_tsv_exact\n";
 for(unsigned i=0;i<paths.size();++i){
  auto f=prepare_jpeg(compressed[i],setup_jpeg);
  const auto id=paths[i].stem().string();
  const auto previous=read((fs::path(tensor_dir)/(id+".bin")).c_str());
  if(previous.size()!=f.rgb.size())throw std::runtime_error("Baseline tensor size mismatch");
  size_t different=0;int max_error=0;
  for(size_t j=0;j<previous.size();++j){int d=std::abs(int(previous[j])-int(f.rgb[j]));if(d)++different;max_error=std::max(max_error,d);}
  tensors_equal+=different==0;
  Stats t;
  runner.fill_planar(0,f.resized,f.left,f.top,t,&previous);
  runner.launch(0,false,t);runner.finish(0,t);
  runner.dump_prefix=(out/id).string();std::vector<Obj> objects;
  expected.push_back(runner.decode(0,t,false,0,&objects));runner.dump_prefix.clear();
  const auto current=read((out/(id+"-detections.tsv")).c_str());
  const auto reference=read((fs::path(baseline_dir)/(id+"-detections.tsv")).c_str());
  const bool same=current==reference;tsv_equal+=same;
  evidence<<id<<"\t"<<f.bgr.cols<<"\t"<<f.bgr.rows<<"\t"<<(different==0)<<"\t"<<different<<"\t"<<max_error<<"\t"<<same<<"\n";
  if(render&&i==0)write_bytes(out/"sample.jpg",render_jpeg(f,objects,setup_jpeg));
 }
 evidence.close();if(!evidence)throw std::runtime_error("Input evidence write failed");
 std::cout<<"Baseline exact RGB="<<tensors_equal<<"/32 detection_TSV="<<tsv_equal<<"/32\n";
 if(tensors_equal!=32 || tsv_equal!=32)
  throw std::runtime_error("Reference qualification failed");
 std::cout<<"Fused planar input exact=32/32 PASS"<<std::endl;
 std::array<JpegFrame,2> slots;Stats t;JpegTimes jt;
 std::vector<double> intervals;std::vector<Obj> objects;
 uint64_t encoded_bytes=0;
 auto load=[&](int slot,unsigned image){
  slots[slot]=prepare_jpeg(compressed[image],jt,true);
  auto& f=slots[slot];
  runner.fill_planar(slot,f.resized,f.left,f.top,t);
  f.resized.release();
 };
 auto finish_frame=[&](int slot,unsigned index){
  objects.clear();if(runner.decode(slot,t,false,0,&objects)!=expected[index%paths.size()])throw std::runtime_error("Timed JPEG output mismatch");
  if(render)encoded_bytes+=render_jpeg(slots[slot],objects,jt).size();
 };
 const auto start=Clock::now();auto previous=start;
 auto record=[&](){auto now=Clock::now();intervals.push_back(std::chrono::duration<double,std::milli>(now-previous).count());previous=now;};
 if(pipe){
  int k=0;load(0,0);runner.launch(0,true,t);
  for(unsigned i=0;i<frames;++i){
   const int next=1-k;
   if(i+1<frames)load(next,(i+1)%paths.size());
   runner.finish(k,t);
   if(i+1<frames)runner.launch(next,true,t);
   finish_frame(k,i);record();k=next;
  }
 }else{
  for(unsigned i=0;i<frames;++i){load(0,i%paths.size());runner.launch(0,false,t);runner.finish(0,t);finish_frame(0,i);record();}
 }
 const double wall=ms(start);
 std::sort(intervals.begin(),intervals.end());
 std::cout<<std::setprecision(9)<<"JPEG_BENCH mode="<<(pipe?"pipeline":"serial")<<" output="<<(render?"render_encode":"detect")<<" frames="<<frames<<" FPS="<<frames*1000.0/wall<<" wall_ms="<<wall<<" interval_p50_ms="<<intervals[(frames+1)/2-1]<<" interval_p99_ms="<<intervals[(frames*99+99)/100-1]<<"\n";
 std::cout<<"STAGES avg_ms jpeg="<<jt.jpeg/frames<<" letterbox="<<jt.letterbox/frames<<" fill="<<t.fill/frames<<" bind="<<t.bind/frames<<" trigger="<<t.submit/frames<<" run_or_residual_wait="<<t.wait/frames<<" invalidate="<<t.invalidate/frames<<" decode_nms="<<t.post/frames<<" draw="<<jt.render/frames<<" jpeg_encode="<<jt.encode/frames<<" encoded_bytes="<<encoded_bytes<<"\n";
 std::cout<<"All timed detections match per-image reference PASS\n";
 return 0;
}



static int worker_output_fd=-1;

static void worker_send(const void* data,size_t n) {
 const auto* p=static_cast<const unsigned char*>(data);

 while(n) {
  ssize_t sent=::write(worker_output_fd,p,n);

  if(sent<0 && errno==EINTR)continue;

  if(sent<=0)
   throw std::runtime_error("Worker protocol write failed");

  p+=sent;
  n-=static_cast<size_t>(sent);
 }
}

static uint32_t worker_read_u32(bool allow_eof=false) {
 unsigned char b[4];
 std::cin.read(reinterpret_cast<char*>(b),4);
 if(allow_eof && std::cin.gcount()==0 && std::cin.eof())
  return 0;
 if(std::cin.gcount()!=4)
  throw std::runtime_error("Incomplete worker header");
 return uint32_t(b[0]) | (uint32_t(b[1])<<8) |
        (uint32_t(b[2])<<16) | (uint32_t(b[3])<<24);
}

static void worker_write_u32(uint32_t n) {
 unsigned char b[4]={
  static_cast<unsigned char>(n),
  static_cast<unsigned char>(n>>8),
  static_cast<unsigned char>(n>>16),
  static_cast<unsigned char>(n>>24)
 };
 worker_send(b,4);
}

static void worker_write(const void* p,size_t n) {
 if(n>16*1024*1024)
  throw std::runtime_error("Worker output too large");
 worker_write_u32(static_cast<uint32_t>(n));
 worker_send(p,n);
}

static int vision_worker(const char* model,
                         const char* a,const char* b) {
 std::cout.flush();
 std::fflush(stdout);

 worker_output_fd=::dup(STDOUT_FILENO);

 if(worker_output_fd<0)
  throw std::runtime_error("Protocol descriptor failed");

 if(::dup2(STDERR_FILENO,STDOUT_FILENO)<0)
  throw std::runtime_error("Diagnostic redirection failed");

 Runner runner;
 runner.init(model,a,b);

 // VIPLite reports the fastest dimension first. The graph handles scaling.
 const auto ip=runner.params(false,0);
 if(ip.num_of_dims!=4 || ip.sizes[0]!=3 || ip.sizes[1]!=640 ||
    ip.sizes[2]!=640 || ip.sizes[3]!=1 ||
    ip.data_format!=VIP_BUFFER_FORMAT_UINT8 ||
    ip.quant_format!=VIP_BUFFER_QUANTIZE_NONE)
  throw std::runtime_error("Radxa worker requires interleaved RGB UINT8 [3,640,640,1], no input quantization");

 std::array<JpegFrame,2> slots;
 worker_send("TCV4",4);
 std::cout.flush();

 while(true) {
  uint32_t count=worker_read_u32(true);
  if(count==0)break;
  if(count>32)
   throw std::runtime_error("Batch exceeds 32 frames");


  size_t total=0;

  auto read_image=[&]() -> Bytes {
   uint32_t n=worker_read_u32();

   if(n<4 || n>8*1024*1024 ||
      total+n>32*1024*1024)
    throw std::runtime_error("Invalid JPEG batch size");

   Bytes image(n);

   if(!std::cin.read(
      reinterpret_cast<char*>(image.data()),n))
    throw std::runtime_error("Incomplete JPEG");

   if(image[0]!=0xff || image[1]!=0xd8)
    throw std::runtime_error("Expected JPEG input");

   total+=n;
   return image;
  };

  Stats t;
  JpegTimes jt;

  auto load=[&](int slot,unsigned i) {
   auto image=read_image();
   slots[slot]=prepare_jpeg(image,jt,false);
   auto& f=slots[slot];

   runner.fill_bytes(slot,f.rgb,t);

   f.resized.release();
  };

  worker_write_u32(count);

  int k=0;
  load(k,0);
  runner.launch(k,true,t);

  for(unsigned i=0;i<count;++i) {
   int next=1-k;

   if(i+1<count)load(next,i+1);

   runner.finish(k,t);

   if(i+1<count)runner.launch(next,true,t);

   std::vector<Obj> objects;
   runner.decode(k,t,false,0,&objects);

   auto& f=slots[k];

   std::ostringstream meta;
   meta<<std::setprecision(9)
       <<"{\"index\":"<<i
       <<",\"width\":"<<f.bgr.cols
       <<",\"height\":"<<f.bgr.rows
       <<",\"letterbox\":{\"width\":"<<f.nw
       <<",\"height\":"<<f.nh
       <<",\"left\":"<<f.left
       <<",\"top\":"<<f.top
       <<"},\"detections\":[";

   bool first=true;
   for(const auto& o:objects) {
    if(!first)meta<<",";
    first=false;

    meta<<"{\"class\":"<<o.cls
        <<",\"confidence\":"<<o.p
        <<",\"x\":"<<o.x
        <<",\"y\":"<<o.y
        <<",\"w\":"<<o.w
        <<",\"h\":"<<o.h<<"}";
   }

   meta<<"]}";
   auto json=meta.str();
   auto jpeg=render_jpeg(f,objects,jt);

   worker_write(json.data(),json.size());
   worker_write(jpeg.data(),jpeg.size());


   k=next;
  }

  std::cout.flush();
 }
 return 0;
}

int main(int argc,char**argv){try{
 if(argc==5 && std::string(argv[1])=="--worker")
  return vision_worker(argv[2],argv[3],argv[4]);

 if(argc==10&&std::string(argv[1])=="--jpeg-corpus"){
  const std::string mode=argv[8],output=argv[9];
  if((mode!="serial"&&mode!="pipeline")||(output!="detect"&&output!="render"))throw std::runtime_error("Invalid JPEG benchmark mode");
  return evaluate_jpeg(argv[2],argv[3],argv[4],argv[5],argv[6],std::stoul(argv[7]),mode=="pipeline",output=="render");
 }
 if(argc==8 && std::string(argv[1])=="--batch"){
  const std::string mode=argv[7];
  if(mode!="stream"&&mode!="vip-only")throw std::runtime_error("invalid batch timing mode");
  return evaluate_batch(argv[2],argv[3],argv[4],std::stoul(argv[5]),std::stoul(argv[6]),mode=="stream");
 }
 if(argc==5 && std::string(argv[1])=="--corpus")return evaluate_corpus(argv[2],argv[3],argv[4]);
 if(argc!=9)throw std::runtime_error("usage: v16 model A B frames resident|stream serial|pipeline|vip-only seconds evidence");
 int n=std::stoi(argv[4]);double seconds=std::stod(argv[7]);std::string mode=argv[5],variant=argv[6],ev=argv[8];
 if(n<10||seconds<0)throw std::runtime_error("bad duration/frame count");
 bool stream=mode=="stream",pipe=variant=="pipeline",viponly=variant=="vip-only";
 Runner r;r.init(argv[1],argv[2],argv[3]);
 auto a=r.run(6,false,stream,true,ev+"/serial"),b=r.run(6,true,stream,true,ev+"/pipeline");
 for(int i=0;i<6;i++)if(a.results[i]!=a.results[i%2]||a.results[i]!=b.results[i])throw std::runtime_error("raw/detection equivalence failed");
 if(a.results[0]==a.results[1])throw std::runtime_error("fixtures have identical outputs");
 auto ref=r.run(6,false,stream,false);auto t=r.run(n,pipe,stream,false,ev,seconds,viponly);
 if(!viponly)for(size_t i=0;i<t.results.size();i++)if(t.results[i]!=ref.results[i%2])throw std::runtime_error("timed detection mismatch");
 print(mode,variant,t);
 std::cout<<"V16 internal equivalence PASS; "<<(viponly?"VIP-only output not decoded during timing":"all timed detections match reference")<<"\n";
 return 0;
 }catch(const std::exception&e){std::cerr<<"STOP: "<<e.what()<<"\n";return 1;}}
