#define main old_main
#include "direct-runner-overlap.cpp"
#undef main

#include <filesystem>
#include <fstream>

static void guard() {
    long hz = 0;
    std::ifstream clock("/sys/class/devfreq/3600000.npu/cur_freq");
    if (!(clock >> hz) || hz != 1116000000)
        throw std::runtime_error("Unexpected NPU clock");

    unsigned sensors = 0;
    for (const auto& entry :
         std::filesystem::directory_iterator("/sys/class/thermal")) {
        if (entry.path().filename().string().rfind("thermal_zone",0) != 0)
            continue;

        long temp = 0;
        std::ifstream sensor(entry.path()/"temp");
        if (!(sensor >> temp))
            throw std::runtime_error("Thermal sensor unavailable");
        ++sensors;
        if (temp >= 75000)
            throw std::runtime_error("Thermal guard");
    }
    if (!sensors)
        throw std::runtime_error("No thermal sensors");
}

int main(int argc, char** argv) {
    try {
        if (argc != 4) return 2;
        guard();

        Runner r;
        r.init(argv[1],argv[2],argv[3]);

        Stats warm;
        r.fill(0,0,warm);

        for (int i=0;i<20;i++) {
            r.launch(0,false,warm);
            r.finish(0,warm);
        }

        guard();
        Stats timing;
        auto start = Clock::now();

        constexpr int frames = 300;

        for (int i=0;i<frames;i++) {
            if (i%25==0) guard();
            r.launch(0,false,timing);
            r.finish(0,timing);
        }

        double elapsed = ms(start);
        guard();

        vip_inference_profile_t prof{};
        auto rc = vip_query_network(
            r.net,VIP_NETWORK_PROP_PROFILING,&prof);

        std::cout << "MODEL=" << argv[1]
                  << " FPS=" << frames*1000.0/elapsed
                  << " interval_ms=" << elapsed/frames
                  << " profile_status=" << int(rc)
                  << " inference_us=" << prof.inference_time
                  << " cycles=" << prof.total_cycle
                  << std::endl;

        return 0;
    } catch(const std::exception& e) {
        std::cerr << "STOP: " << e.what() << std::endl;
        return 1;
    }
}
