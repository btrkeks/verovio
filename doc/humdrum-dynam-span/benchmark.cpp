#include "object.h"
#include "toolkit.h"

#include <chrono>
#include <ctime>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

int main(int argc, char **argv)
{
    if (argc != 4) return 2;
    vrv::Toolkit toolkit(false);
    if (!toolkit.SetResourcePath(argv[1])) return 3;
    if (!toolkit.SetOptions("{\"inputFrom\":\"humdrum\",\"breaks\":\"encoded\",\"pageWidth\":2100,"
                            "\"adjustPageHeight\":true,\"header\":\"none\",\"footer\":\"none\",\"scale\":40}"))
        return 4;
    std::ifstream manifest(argv[2]);
    std::vector<std::string> sources;
    std::string path;
    while (std::getline(manifest, path)) {
        std::ifstream file(path);
        if (!file) return 5;
        sources.emplace_back(std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>());
    }
    if (sources.size() != 200) return 6;
    std::cout << "ready\n" << std::flush;
    double loadMs = 0.0;
    double renderMs = 0.0;
    double cpuMs = 0.0;
    size_t bytes = 0;
    std::ofstream sizes(argv[3]);
    for (const auto &source : sources) {
        std::string request;
        if (!std::getline(std::cin, request)) return 9;
        vrv::Object::SeedID(1);
        const auto start = std::chrono::steady_clock::now();
        const auto cpuStart = std::clock();
        if (!toolkit.LoadData(source)) return 7;
        const auto loaded = std::chrono::steady_clock::now();
        const std::string svg = toolkit.RenderToSVG(1);
        const auto cpuEnd = std::clock();
        const auto rendered = std::chrono::steady_clock::now();
        const double cpu = 1000.0 * (cpuEnd - cpuStart) / CLOCKS_PER_SEC;
        cpuMs += cpu;
        if (svg.find("<svg") == std::string::npos || svg.find("class=\"note\"") == std::string::npos) return 8;
        const double load = std::chrono::duration<double, std::milli>(loaded - start).count();
        const double render = std::chrono::duration<double, std::milli>(rendered - loaded).count();
        loadMs += load;
        renderMs += render;
        bytes += svg.size();
        sizes << svg.size() << '\n';
        std::cout << "{\"load_ms\":" << load << ",\"render_ms\":" << render << ",\"cpu_ms\":" << cpu
                  << ",\"svg_bytes\":" << svg.size() << "}\n"
                  << std::flush;
    }
    std::cout << "{\"pages\":" << sources.size() << ",\"svg_bytes\":" << bytes << ",\"load_ms\":" << loadMs
              << ",\"render_ms\":" << renderMs << ",\"cpu_ms\":" << cpuMs << ",\"total_ms\":" << loadMs + renderMs
              << "}\n";
}
