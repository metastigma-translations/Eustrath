#include "eustrath/field_map.hpp"

#include <cctype>
#include <fstream>
#include <sstream>
#include <stdexcept>

namespace eustrath {

const std::string& FieldMap::at(std::size_t x, std::size_t y) const {
    if (x >= width || y >= height) {
        throw std::out_of_range("field-map coordinate out of range");
    }
    return tiles[y * width + x];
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
        std::string token;

        while (rowStream >> token) {
            const bool valid = token == "--" ||
                (token.size() == 2 &&
                 std::isalnum(static_cast<unsigned char>(token[0])) != 0 &&
                 std::isalnum(static_cast<unsigned char>(token[1])) != 0);
            if (!valid) {
                throw std::runtime_error(
                    "invalid .fd tile token at line " + std::to_string(lineNumber) + ": " + token);
            }
            row.push_back(token);
        }

        if (row.empty()) {
            continue;
        }
        if (map.width == 0) {
            map.width = row.size();
        }
        if (row.size() != map.width) {
            throw std::runtime_error(
                ".fd row width mismatch at line " + std::to_string(lineNumber) +
                ": expected " + std::to_string(map.width) +
                ", got " + std::to_string(row.size()));
        }

        map.tiles.insert(map.tiles.end(), row.begin(), row.end());
        ++map.height;
    }

    if (map.width == 0 || map.height == 0) {
        throw std::runtime_error(".fd map is empty");
    }
    return map;
}

std::string readTextFile(const std::string& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) {
        throw std::runtime_error("cannot open file: " + path);
    }

    std::ostringstream contents;
    contents << input.rdbuf();
    if (input.bad()) {
        throw std::runtime_error("failed while reading file: " + path);
    }
    return contents.str();
}

} // namespace eustrath
