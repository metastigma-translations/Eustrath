#pragma once
#include <cstddef>
#include <string>
#include <vector>
namespace eustrath {
struct ScenarioSummary {
    std::size_t sectionCount = 0;
    std::size_t sectionOneDirectiveCount = 0;
    std::vector<std::string> sectionLabels;
};
std::vector<unsigned char> readBinaryFile(const std::string& path);
std::string loadScenarioText(const std::string& path);
ScenarioSummary inspectScenarioStructure(const std::string& text);
} // namespace eustrath
