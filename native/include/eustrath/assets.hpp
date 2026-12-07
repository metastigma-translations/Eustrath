#pragma once

#include <SDL3/SDL.h>
#include <SDL3_mixer/SDL_mixer.h>

#include <cstddef>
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
    void switchTheme(std::string_view theme) noexcept;
    void shutdown() noexcept;

private:
    MIX_Mixer* mixer_ = nullptr;
    MIX_Track* track_ = nullptr;
    MIX_Audio* currentAudio_ = nullptr;
    std::string currentTheme_;
    bool audioSubsystemInitialized_ = false;
    bool mixerInitialized_ = false;
};

std::vector<std::u32string> loadOpeningTextAsset();
std::vector<std::u32string> loadAboutTextAsset();

} // namespace eustrath
