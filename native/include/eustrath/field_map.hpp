#pragma once
#include <cstddef>
#include <string>
#include <vector>
namespace eustrath {
struct FieldMap {
    std::size_t width = 0, height = 0;
    std::vector<std::string> tiles;
    const std::string& at(std::size_t x, std::size_t y) const;
};
FieldMap parseFieldMap(const std::string& text);
std::string readTextFile(const std::string& path);
} // namespace eustrath
