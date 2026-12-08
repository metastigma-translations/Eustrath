#include "eustrath/scenario.hpp"

#include "eustrath/des.hpp"

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace eustrath {
namespace {

std::string trim(const std::string& value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) {
        return {};
    }
    const auto last = value.find_last_not_of(" \t\r\n");
    return value.substr(first, last - first + 1);
}

std::string lower(std::string value) {
    std::transform(value.begin(), value.end(), value.begin(),
        [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    return value;
}

bool parseSectionMarker(
    const std::string& sourceLine, const char* markerName, std::string& label) {
    auto line = trim(sourceLine);
    const auto comment = line.find(';');
    if (comment != std::string::npos) {
        line = trim(line.substr(0, comment));
    }

    const std::string prefix = std::string("<") + markerName;
    if (line.size() <= prefix.size() || line.compare(0, prefix.size(), prefix) != 0) {
        return false;
    }
    if (line[prefix.size()] != ' ' && line[prefix.size()] != '\t') {
        return false;
    }
    if (line.back() != '>') {
        return false;
    }

    label = trim(line.substr(prefix.size(), line.size() - prefix.size() - 1));
    return !label.empty();
}

} // namespace

std::vector<unsigned char> readBinaryFile(const std::string& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) {
        throw std::runtime_error("cannot open file: " + path);
    }

    std::vector<unsigned char> contents{
        std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
    if (input.bad()) {
        throw std::runtime_error("failed while reading file: " + path);
    }
    return contents;
}

std::string loadScenarioText(const std::string& path) {
    const auto bytes = readBinaryFile(path);
    if (lower(std::filesystem::path(path).extension().string()) == ".isn") {
        const std::vector<std::uint8_t> encrypted(bytes.begin(), bytes.end());
        const auto plain = decryptScenarioBytes(encrypted, kScenarioKey);
        return std::string(plain.begin(), plain.end());
    }
    return std::string(bytes.begin(), bytes.end());
}

ScenarioSummary inspectScenarioStructure(const std::string& text) {
    ScenarioSummary summary;
    std::istringstream input(text);
    std::string rawLine;
    std::string openLabel;
    bool inSectionOne = false;
    bool sectionOneClosed = false;

    while (std::getline(input, rawLine)) {
        const auto line = trim(rawLine);
        if (line.empty() || line.front() == ';') {
            continue;
        }

        std::string label;
        if (parseSectionMarker(line, "begin", label)) {
            if (!openLabel.empty()) {
                throw std::runtime_error("nested scenario section marker: " + label);
            }
            openLabel = label;
            summary.sectionLabels.push_back(label);
            ++summary.sectionCount;
            inSectionOne = (label == "1");
            continue;
        }

        if (parseSectionMarker(line, "end", label)) {
            if (openLabel.empty() || openLabel != label) {
                throw std::runtime_error("unmatched scenario end marker: " + label);
            }
            if (label == "1") {
                sectionOneClosed = true;
            }
            openLabel.clear();
            inSectionOne = false;
            continue;
        }

        if (inSectionOne && line.front() == '#') {
            ++summary.sectionOneDirectiveCount;
        }
    }

    if (!openLabel.empty()) {
        throw std::runtime_error("unclosed scenario section: " + openLabel);
    }
    const auto hasSectionOne = std::find(
        summary.sectionLabels.begin(), summary.sectionLabels.end(), "1");
    if (hasSectionOne == summary.sectionLabels.end() || !sectionOneClosed) {
        throw std::runtime_error("scenario does not contain a complete <begin 1> section");
    }
    return summary;
}

} // namespace eustrath
