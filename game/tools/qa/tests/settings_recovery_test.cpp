// Regression test for the corrupt settings.cfg recovery (patches 2950-2959).
// Build against a prepared tree (see qa_runner.py check_cpp_settings_recovery).
#include "Game/Settings.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>

int main() {
    namespace fs = std::filesystem;
    const fs::path dir = fs::temp_directory_path() / "frontborne_settings_recovery_test";
    std::error_code ec;
    fs::remove_all(dir, ec);
    fs::create_directories(dir, ec);
    const fs::path file = dir / "settings.cfg";
    {
        std::ofstream out(file, std::ios::binary);
        out << "[broken\n";   // a section header without ']': the config parser refuses it
    }
    lsf::Settings::set_file(file);
    lsf::Settings s;
    s.load();
    const bool backup = fs::is_regular_file(file.string() + ".bad", ec);
    const bool defaults = s.fov == 80.0f && s.sensitivity == 1.0f && !s.first_run;
    fs::remove_all(dir, ec);
    if (backup && defaults) {
        std::cout << "settings_recovery_test: PASS (bad file kept as .bad, defaults restored)\n";
        return 0;
    }
    std::cout << "settings_recovery_test: FAIL backup=" << backup << " defaults=" << defaults
              << " fov=" << s.fov << " first_run=" << s.first_run << "\n";
    return 1;
}
