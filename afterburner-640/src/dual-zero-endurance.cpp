#define main v35_original_main
#include "direct-runner-overlap.cpp"
#undef main

#include <optional>
#include <sstream>

#include <thread>
#include <mutex>
#include <condition_variable>
#include <pthread.h>
#include <sched.h>


namespace fs = std::filesystem;
using Ns = std::chrono::nanoseconds;
constexpr int streams = 4;
constexpr int64_t second = 1000000000;

struct Work {
    int stream;
    int sequence;
    int fixture;
    int64_t scheduled_ns;
};

struct Scheduler {
    Clock::time_point start;
    int seconds;
    int per_stream;
    std::array<std::vector<int>,streams> inputs;
    std::array<int,streams> cursors{};

    int64_t elapsed_ns() const { return std::chrono::duration_cast<Ns>(Clock::now()-start).count(); }
    int64_t scheduled_ns(int stream, int sequence) const {
        const int rate = per_stream*streams;
        return ((int64_t(sequence)*streams+stream)*second+rate-1)/rate;
    }

    std::optional<Work> ready(bool wait) {
        for (;;) {
            auto now = elapsed_ns();
            if (now >= seconds*second) return {};
            const auto last_tick = now*per_stream*streams/second;
            auto next = seconds*second;
            std::optional<Work> selected;
            for (int stream = 0; stream < streams; ++stream) {
                if (cursors[stream] >= seconds*per_stream) continue;
                auto due = scheduled_ns(stream,cursors[stream]);
                if (due > now) { next = std::min(next,due); continue; }
                // Keep the newest released frame from this stream.
                const int latest = (last_tick-stream)/streams;
                due = scheduled_ns(stream,latest);
                const auto& corpus = inputs[stream];
                if (!selected || due < selected->scheduled_ns)
                    selected = Work{stream,latest,corpus[latest%corpus.size()],due};
            }
            if (selected) {
                cursors[selected->stream] = selected->sequence + 1;
                return selected;
            }
            if (!wait) return {};
            std::this_thread::sleep_until(start+Ns(next));
        }
    }
};

static void thermal_check(int elapsed_s) {
    std::ifstream freq("/sys/class/devfreq/3600000.npu/cur_freq");
    int hz = 0;
    if (!(freq >> hz) || hz != 1116000000) throw std::runtime_error("NPU left the verified 1116 MHz operating point");
    int highest = 0;
    for (const auto& entry : fs::directory_iterator("/sys/class/thermal")) {
        if (entry.path().filename().string().rfind("thermal_zone",0) != 0) continue;
        std::ifstream temperature(entry.path()/"temp");
        int celsius_milli = 0;
        if (!(temperature >> celsius_milli)) throw std::runtime_error("thermal telemetry unavailable");
        highest = std::max(highest,celsius_milli);
    }
    std::cerr << "telemetry_s=" << elapsed_s << " npu_hz=" << hz << " peak_mC=" << highest << '\n';
    if (highest >= 75000) throw std::runtime_error("thermal guard tripped at 75 C");
}

static void emit(const Work& work, int64_t completed, const std::vector<Obj>& objects) {
    std::ostringstream message;
    message << "{\"type\":\"frame\",\"stream\":" << work.stream << ",\"sequence\":" << work.sequence
            << ",\"fixture\":" << work.fixture << ",\"scheduled_ns\":" << work.scheduled_ns
            << ",\"completed_ns\":" << completed << ",\"detections\":[" << std::setprecision(9);
    for (size_t i = 0; i < objects.size(); ++i) {
        if (i) message << ',';
        const auto& o = objects[i];
        message << '[' << o.cls << ',' << o.p << ',' << o.x << ',' << o.y << ',' << o.w << ',' << o.h << ']';
    }
    message << "]}\n";
    std::cout << message.str() << std::flush;
    if (!std::cout) throw std::runtime_error("metadata output disconnected");
}

int main(int argc, char** argv) {
    try {
        if (argc != 5) throw std::runtime_error("usage: four-stream model fixture_directory seconds fps_per_stream");
        const int seconds = std::stoi(argv[3]);
        if (seconds < 5 || seconds > 3600) throw std::runtime_error("duration must be 5Ã¢â‚¬â€œ600 seconds");
        const int per_stream = std::stoi(argv[4]);
        if (per_stream < 1 || per_stream > 35) throw std::runtime_error("per-stream rate must be 1Ã¢â‚¬â€œ35 FPS");
        std::vector<fs::path> paths;
        for (const auto& entry : fs::directory_iterator(argv[2]))
            if (entry.is_regular_file() && entry.path().extension()==".bin") paths.push_back(entry.path());
        std::sort(paths.begin(),paths.end());
        if (paths.size()!=88) throw std::runtime_error("expected the original 88 fixtures");

        Runner runner;
        runner.init(argv[1],paths[0].c_str(),paths[1].c_str());
        Stats work_stats;
        std::vector<Bytes> frames;
        std::vector<uint64_t> expected;
        Scheduler scheduler{Clock::time_point{},seconds,per_stream,{},{}};
        for (size_t i = 0; i < paths.size(); ++i) {
            auto rgb = read(paths[i].c_str());
            if (rgb.size()!=640*640*3) throw std::runtime_error("fixture byte count mismatch");
            frames.push_back(runner.prepack(rgb));
            scheduler.inputs[(i/4)%streams].push_back(int(i));
            runner.fill_prepacked(0,frames.back(),work_stats);
            runner.launch(0,false,work_stats);
            runner.finish(0,work_stats);
            expected.push_back(runner.decode(0,work_stats,false));
            runner.add_resident(frames.back());
        }


        work_stats=Stats{};
        thermal_check(0);


        struct Job {
            Work work{};
            int slot=-1;
            std::vector<const void*> views;
        };

        std::array<Job,2> queue;
        std::array<std::vector<const void*>,2> mapped_outputs;
        std::array<bool,2> busy{{false,false}};

        for(auto& job:queue)
            job.views.reserve(3);
        for(auto& mapped:mapped_outputs)
            mapped.reserve(3);

        std::mutex mutex;
        std::condition_variable cv;

        size_t rd=0,wr=0,count=0;
        bool closed=false,aborted=false,ready=false;
        std::exception_ptr worker_error;

        Stats cpu_stats;
        int delivered=0,submitted=0;
        double handoff_ms=0,queue_ms=0,reclaim_ms=0,slot_wait_ms=0;

        std::thread worker([&]{
            try {
                cpu_set_t mask;
                CPU_ZERO(&mask);
                CPU_SET(6,&mask);

                if(pthread_setaffinity_np(
                    pthread_self(),sizeof(mask),&mask)!=0)
                    throw std::runtime_error("CPU6 affinity failed");

                {
                    std::lock_guard<std::mutex> lock(mutex);
                    ready=true;
                }
                cv.notify_all();

                std::vector<Obj> detections;


                for(;;){
                    size_t index;

                    {
                        std::unique_lock<std::mutex> lock(mutex);
                        cv.wait(lock,[&]{
                            return count || closed || aborted;
                        });
                        if(aborted || (closed && !count))
                            break;
                        index=rd;
                    }

                    auto& job=queue[index];

                    const auto actual=runner.decode(
                        job.slot,cpu_stats,false,0,&detections,&job.views);

                    if(actual!=expected[job.work.fixture])
                        throw std::runtime_error(
                            "CPU6 detection hash mismatch");

                    emit(job.work,scheduler.elapsed_ns(),detections);
                    ++delivered;

                    {
                        std::lock_guard<std::mutex> lock(mutex);
                        busy[job.slot]=false;
                        rd=(rd+1)%queue.size();
                        --count;
                    }
                    cv.notify_all();
                }
            } catch(...) {
                {
                    std::lock_guard<std::mutex> lock(mutex);
                    worker_error=std::current_exception();
                    aborted=true;
                }
                cv.notify_all();
            }
        });

        try {
            {
                std::unique_lock<std::mutex> lock(mutex);
                cv.wait(lock,[&]{
                    return ready || worker_error;
                });
                if(worker_error)
                    std::rethrow_exception(worker_error);
            }

            std::cout << "{\"type\":\"start\",\"streams\":4,"
                      << "\"per_stream_fps\":" << per_stream
                      << ",\"seconds\":" << seconds << "}\n"
                      << std::flush;

            scheduler.start=Clock::now();
std::cerr << "benchmark_start_utc_ns="
          << std::chrono::duration_cast<std::chrono::nanoseconds>(
             std::chrono::system_clock::now().time_since_epoch()).count()
          << std::endl;


            int slot=0,sensor_at=1;
            auto current=scheduler.ready(true);

            auto launch=[&](int target,const Work& frame){
                const auto wait_start=Clock::now();

                {
                    std::unique_lock<std::mutex> lock(mutex);
                    cv.wait(lock,[&]{
                        return !busy[target] || worker_error;
                    });

                    if(worker_error)
                        std::rethrow_exception(worker_error);
                }

                slot_wait_ms+=ms(wait_start);

                const auto reclaim_start=Clock::now();

                if(!mapped_outputs[target].empty())
                    runner.unmap_outputs(
                        target,mapped_outputs[target]);

                reclaim_ms+=ms(reclaim_start);

                runner.select_resident(frame.fixture);
                runner.launch(target,true,work_stats);
            };

            if(!current)
                throw std::runtime_error("No frames released");

            launch(slot,*current);



            while(current){
                runner.wait_only(work_stats);

                auto next=scheduler.ready(false);

                if(next)
                    launch(1-slot,*next);

                size_t index;
                auto queue_start=Clock::now();

                {
                    std::unique_lock<std::mutex> lock(mutex);
                    cv.wait(lock,[&]{
                        return count<queue.size() || worker_error;
                    });
                    if(worker_error)
                        std::rethrow_exception(worker_error);
                    index=wr;
                }

                queue_ms+=ms(queue_start);


                auto handoff_start=Clock::now();

                runner.invalidate(slot,work_stats);
                runner.map_outputs(slot,mapped_outputs[slot]);

                auto& job=queue[index];
                job.work=*current;
                job.slot=slot;
                job.views=mapped_outputs[slot];

                handoff_ms+=ms(handoff_start);

                {
                    std::lock_guard<std::mutex> lock(mutex);
                    busy[slot]=true;
                    wr=(wr+1)%queue.size();
                    ++count;
                }

                cv.notify_all();
                ++submitted;

                if(scheduler.elapsed_ns()>=sensor_at*second)
                    thermal_check(sensor_at++);

                if(!next){
                    next=scheduler.ready(true);
                    if(next)
                        launch(1-slot,*next);
                }

                slot=1-slot;
                current=next;
            }

            {
                std::lock_guard<std::mutex> lock(mutex);
                closed=true;
            }
            cv.notify_all();
            worker.join();

            for(int k=0;k<2;k++)
                if(!mapped_outputs[k].empty())
                    runner.unmap_outputs(k,mapped_outputs[k]);

            if(worker_error)
                std::rethrow_exception(worker_error);

        } catch(...) {
            {
                std::lock_guard<std::mutex> lock(mutex);
                aborted=true;
                closed=true;
            }
            cv.notify_all();

            if(worker.joinable())
                worker.join();

            try {
                if(runner.pending)
                    runner.wait_only(work_stats);

                for(int k=0;k<2;k++)
                    if(!mapped_outputs[k].empty())
                        runner.unmap_outputs(k,mapped_outputs[k]);
            } catch(...) {}

            throw;
        }

        if(!delivered || submitted!=delivered)
            throw std::runtime_error("Incomplete CPU6 delivery");

        thermal_check(seconds);

        std::cout << "{\"type\":\"done\",\"delivered\":"
                  << delivered << "}\n" << std::flush;

        std::cerr << "ZERO_COPY_PROFILE frames=" << delivered
                  << " npu_wait_ms=" << work_stats.wait/delivered
                  << " handoff_ms=" << handoff_ms/delivered
                  << " reclaim_ms=" << reclaim_ms/delivered
                  << " slot_wait_ms=" << slot_wait_ms/delivered
                  << " queue_ms=" << queue_ms/delivered
                  << " cpu6_post_ms=" << cpu_stats.post/delivered
                  << std::endl;
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "STOP: " << error.what() << '\n';
        return 1;
    }
}
