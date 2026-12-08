#pragma once
#include <SDL3/SDL.h>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
namespace eustrath {
class MenuAssets {
public:
    MenuAssets() = default;
    ~MenuAssets();
    MenuAssets(const MenuAssets&) = delete;
    MenuAssets& operator=(const MenuAssets&) = delete;
    std::size_t load(SDL_Renderer* renderer);
    SDL_Texture* texture(std::string_view name) const noexcept;
    void destroy() noexcept;
private:
    std::unordered_map<std::string, SDL_Texture*> textures_;
};
class MusicPlayer {
public:
    MusicPlayer() = default;
    ~MusicPlayer();
    MusicPlayer(const MusicPlayer&) = delete;
    MusicPlayer& operator=(const MusicPlayer&) = delete;
    void initialize() noexcept;
    void playBgmName(std::string_view name) noexcept;
    void stop() noexcept;
    void shutdown() noexcept;
private:
    static void SDLCALL provideAudio(void* userdata, SDL_AudioStream* stream, int additionalAmount, int totalAmount);
    SDL_AudioStream* stream_ = nullptr;
    std::vector<std::uint8_t> pcm_;
    std::size_t pcmOffset_ = 0;
    std::string currentBgmId_;
    bool audioSubsystemInitialized_ = false;
};
std::vector<std::u32string> loadOpeningTextAsset();
std::vector<std::u32string> loadAboutTextAsset();
} // namespace eustrath
