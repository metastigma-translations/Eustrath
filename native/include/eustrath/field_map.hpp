#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace eustrath {

struct FieldMap {
    std::size_t width = 0;
    std::size_t height = 0;
    std::vector<std::string> tiles;
    std::vector<std::uint16_t> fieldTypes;

    const std::string& at(std::size_t x, std::size_t y) const;
    std::uint16_t typeAt(std::size_t x, std::size_t y) const;
};

std::uint16_t nativeFieldTypeForCode(const std::string& code);
std::int16_t nativeMovementCost(std::uint16_t fieldType, int movementType);
FieldMap parseFieldMap(const std::string& text);
std::string readTextFile(const std::string& path);

} // namespace eustrath
