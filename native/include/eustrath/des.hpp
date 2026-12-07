#pragma once
#include <array>
#include <cstdint>
#include <vector>
namespace eustrath {
using DesKey = std::array<std::uint8_t, 8>;
using DesBlock = std::array<std::uint8_t, 8>;
DesBlock desDecryptBlock(const DesBlock& block, const DesKey& key);
std::vector<std::uint8_t> decryptScenarioBytes(const std::vector<std::uint8_t>& encrypted, const DesKey& key);
inline constexpr DesKey kScenarioKey{0x09,0x8b,0x55,0xf4,0x83,0xc2,0x10,0x89};
} // namespace eustrath
