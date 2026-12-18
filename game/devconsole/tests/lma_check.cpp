// lma_check: reads LMA/FXA/FXM files with the game's own loader (Shared/SF/Lma.cpp).
// Built by the devconsole round-trip check on a prepared source tree:
//   g++ -std=c++23 -I<game>/Shared -I<game>/Shared/Engine -I<game>/vendor ... \
//       game/devconsole/tests/lma_check.cpp <game>/Shared/SF/Lma.cpp -o lma_check
// Usage: lma_check <file1.lma> [file2.lma ...]  (exit 0 when every file reads cleanly)
#include "SF/Lma.hpp"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    if (argc < 2) {
        std::printf("usage: lma_check <file.lma> [...]\n");
        return 2;
    }
    int bad = 0;
    for (int i = 1; i < argc; ++i) {
        std::ifstream f(std::filesystem::path(argv[i]), std::ios::binary);
        std::vector<char> raw((std::istreambuf_iterator<char>(f)), {});
        if (raw.empty()) {
            std::printf("%s: unreadable or empty\n", argv[i]);
            ++bad;
            continue;
        }
        std::string err;
        auto model = sf::read_lma(std::span<const std::byte>(reinterpret_cast<const std::byte*>(raw.data()), raw.size()), &err);
        if (!model) {
            std::printf("%s: REJECTED: %s\n", argv[i], err.c_str());
            ++bad;
            continue;
        }
        size_t verts = 0;
        for (const auto& m : model->meshes)
            for (const auto& s : m.submeshes) verts += s.vertices.size();
        std::printf("%s: OK nodes=%zu meshes=%zu materials=%zu verts=%zu tris=%zu motion=%zu\n", argv[i], model->nodes.size(),
                    model->meshes.size(), model->materials.size(), verts, model->triangle_count(), model->motion.size());
        for (const auto& mat : model->materials)
            std::printf("   material %s layer %s\n", mat.name.c_str(), mat.layers.empty() ? "-" : mat.layers.front().c_str());
    }
    return bad ? 1 : 0;
}
