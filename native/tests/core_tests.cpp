#include "eustrath/des.hpp"
#include "eustrath/field_map.hpp"
#include "eustrath/scenario.hpp"

#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

void testDesKnownVectorAndScenarioTail() {
    const eustrath::DesKey key{
        0x13,0x34,0x57,0x79,0x9b,0xbc,0xdf,0xf1
    };
    const eustrath::DesBlock cipher{
        0x85,0xe8,0x13,0x54,0x0f,0x0a,0xb4,0x05
    };
    const eustrath::DesBlock expected{
        0x01,0x23,0x45,0x67,0x89,0xab,0xcd,0xef
    };
    require(eustrath::desDecryptBlock(cipher, key) == expected, "DES known vector failed");

    std::vector<std::uint8_t> input(cipher.begin(), cipher.end());
    input.insert(input.end(), {0xaa, 0xbb, 0xcc});
    const auto output = eustrath::decryptScenarioBytes(input, key);
    require(output.size() == input.size(), "DES scenario changed file length");
    for (std::size_t i = 0; i < expected.size(); ++i) {
        require(output[i] == expected[i], "DES scenario block mismatch");
    }
    require(output[8] == 0xaa && output[9] == 0xbb && output[10] == 0xcc,
            "DES scenario short tail must remain unchanged");
}

void testFieldMap() {
    const auto map = eustrath::parseFieldMap("pl rd --\nwd hl ff\n");
    require(map.width == 3 && map.height == 2, ".fd dimensions are wrong");
    require(map.at(0, 0) == "pl" && map.at(2, 0) == "--", ".fd tile order is wrong");
    bool rejected = false;
    try {
        (void)eustrath::parseFieldMap("pl rd\nwd\n");
    } catch (const std::runtime_error&) {
        rejected = true;
    }
    require(rejected, "ragged .fd map was not rejected");
}

void testScenarioSectionOne() {
    const std::string script =
        "<begin header>\n#stage: sample\n<end header>\n"
        "<begin 1> ; native event annotation\n; #ignored\n#unit: UnitA\nSpeaker: dialogue\n<end 1>\n"
        "<begin 2>\n#move: UnitA\n<end 2>\n";
    const auto report = eustrath::inspectScenarioStructure(script);
    require(report.sectionCount == 3, "scenario section count is wrong");
    require(report.sectionOneDirectiveCount == 1, "section 1 directive count is wrong");
}

} // namespace

int main() {
    try {
        testDesKnownVectorAndScenarioTail();
        testFieldMap();
        testScenarioSectionOne();
        std::cout << "Eustrath native core tests passed\n";
        return 0;
    } catch (const std::exception& exception) {
        std::cerr << "Native core test failed: " << exception.what() << "\n";
        return 1;
    }
}
