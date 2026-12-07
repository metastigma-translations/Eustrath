#include "eustrath/field_map.hpp"

#include <array>
#include <cctype>
#include <fstream>
#include <sstream>
#include <stdexcept>

namespace eustrath {
namespace {

struct NativeFieldType {
    const char* code;
    std::array<std::int16_t, 3> movementCosts;
};

// DLFieldInfoTable native order: fieldType 0..36.
// The first three signed-short values are Walk, Hover and Fly costs.
constexpr std::array<NativeFieldType, 37> kNativeFieldTypes{{
    {"nl", {255,255,255}}, {"pl", {1,1,1}}, {"hl", {2,1,1}},
    {"wo", {2,1,1}}, {"fr", {2,2,1}}, {"wd", {1,1,1}},
    {"pt", {3,2,1}}, {"l1", {2,1,1}}, {"l2", {3,2,1}},
    {"l3", {4,2,1}}, {"r1", {3,2,1}}, {"r2", {4,2,1}},
    {"ws", {1,1,1}}, {"rk", {3,2,1}}, {"bd", {2,1,1}},
    {"fm", {2,1,1}}, {"fa", {1,1,1}}, {"rp", {2,2,1}},
    {"ob", {4,3,1}}, {"rd", {1,1,1}}, {"v1", {2,2,1}},
    {"v2", {3,3,1}}, {"cr", {5,3,1}}, {"m1", {2,2,1}},
    {"m2", {3,3,1}}, {"fg", {2,1,1}}, {"s1", {1,1,1}},
    {"s2", {2,1,1}}, {"ic", {2,1,1}}, {"cf", {128,128,1}},
    {"sp", {2,2,1}}, {"w1", {4,2,1}}, {"w2", {128,3,1}},
    {"ff", {2,2,1}}, {"ds", {2,2,1}}, {"op", {1,1,1}},
    {"--", {255,255,255}}
}};

} // namespace

std::uint16_t nativeFieldTypeForCode(const std::string& code) {
    for (std::size_t i = 0; i < kNativeFieldTypes.size(); ++i) {
        if (code == kNativeFieldTypes[i].code) return static_cast<std::uint16_t>(i);
    }
    throw std::runtime_error("unknown native field code: " + code);
}

std::int16_t nativeMovementCost(std::uint16_t fieldType, int movementType) {
    if (fieldType >= kNativeFieldTypes.size()) {
        throw std::out_of_range("native fieldType is outside the 0..36 table");
    }
    if (movementType < 0 || movementType > 2) {
        throw std::out_of_range("native movementType must be Walk(0), Hover(1), or Fly(2)");
    }
    return kNativeFieldTypes[fieldType].movementCosts[static_cast<std::size_t>(movementType)];
}

const std::string& FieldMap::at(std::size_t x, std::size_t y) const {
    if (x >= width || y >= height) throw std::out_of_range("field-map coordinate out of range");
    return tiles[y * width + x];
}

std::uint16_t FieldMap::typeAt(std::size_t x, std::size_t y) const {
    if (x >= width || y >= height) throw std::out_of_range("field-map coordinate out of range");
    return fieldTypes[y * width + x];
}

FieldMap parseFieldMap(const std::string& text) {
    FieldMap map;
    std::istringstream input(text);
    std::string line;
    std::size_t lineNumber = 0;

    while (std::getline(input, line)) {
        ++lineNumber;
        std::istringstream rowStream(line);
        std::vector<std::string> row;
        std::vector<std::uint16_t> typeRow;
        std::string token;
        while (rowStream >> token) {
            const bool valid = token == "--" ||
                (token.size() == 2 &&
                 std::isalnum(static_cast<unsigned char>(token[0])) != 0 &&
                 std::isalnum(static_cast<unsigned char>(token[1])) != 0);
            if (!valid) {
                throw std::runtime_error("invalid .fd tile token at line " +
                                         std::to_string(lineNumber) + ": " + token);
            }
            row.push_back(token);
            typeRow.push_back(nativeFieldTypeForCode(token));
        }
        if (row.empty()) continue;
        if (map.width == 0) map.width = row.size();
        if (row.size() != map.width) {
            throw std::runtime_error(".fd row width mismatch at line " +
                                     std::to_string(lineNumber) + ": expected " +
                                     std::to_string(map.width) + ", got " +
                                     std::to_string(row.size()));
        }
        map.tiles.insert(map.tiles.end(), row.begin(), row.end());
        map.fieldTypes.insert(map.fieldTypes.end(), typeRow.begin(), typeRow.end());
        ++map.height;
    }
    if (map.width == 0 || map.height == 0) throw std::runtime_error(".fd map is empty");
    return map;
}

std::string readTextFile(const std::string& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) throw std::runtime_error("cannot open file: " + path);
    std::ostringstream contents;
    contents << input.rdbuf();
    if (input.bad()) throw std::runtime_error("failed while reading file: " + path);
    return contents.str();
}

} // namespace eustrath
