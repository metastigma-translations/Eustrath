#include "eustrath/assets.hpp"

#include <SDL3_image/SDL_image.h>

#include <algorithm>
#include <array>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace eustrath {
namespace {

std::vector<std::filesystem::path> resourceRoots() {
    std::vector<std::filesystem::path> roots;
    if (const char* base = SDL_GetBasePath(); base && *base) {
        roots.emplace_back(base);
    }

    std::error_code error;
    const auto current = std::filesystem::current_path(error);
    if (!error) {
        roots.push_back(current);
    }

    std::vector<std::filesystem::path> unique;
    for (const auto& root : roots) {
        const auto normalized = root.lexically_normal();
        if (std::find(unique.begin(), unique.end(), normalized) == unique.end()) {
            unique.push_back(normalized);
        }
    }
    return unique;
}

std::optional<std::filesystem::path> findResourceFile(std::string_view filename) {
    static const std::array<std::string_view, 19> folders{{
        "", "Resources", "resources", "Assets", "assets", "Data", "data",
        "GameData", "GameData/Resources", "GameData/Assets",
        "Music", "music", "BGM", "bgm", "Audio", "audio",
        "GameData/Music", "GameData/BGM", "Data/Music"
    }};

    std::error_code error;
    for (const auto& root : resourceRoots()) {
        for (const auto folder : folders) {
            const auto directory = folder.empty()
                ? root : root / std::filesystem::path(std::string(folder));
            const auto candidate = directory / std::filesystem::path(std::string(filename));
            if (std::filesystem::is_regular_file(candidate, error) && !error) {
                return candidate;
            }
            error.clear();
        }
    }
    return std::nullopt;
}

std::string readWholeFile(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) {
        return {};
    }
    std::string contents{
        std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
    if (input.bad()) {
        return {};
    }
    if (contents.size() >= 3 &&
        static_cast<unsigned char>(contents[0]) == 0xEF &&
        static_cast<unsigned char>(contents[1]) == 0xBB &&
        static_cast<unsigned char>(contents[2]) == 0xBF) {
        contents.erase(0, 3);
    }
    return contents;
}

std::u32string utf8ToUtf32(std::string_view input) {
    std::u32string output;
    output.reserve(input.size());

    for (std::size_t i = 0; i < input.size();) {
        const auto first = static_cast<unsigned char>(input[i]);
        char32_t codepoint = 0;
        std::size_t length = 0;

        if (first < 0x80) {
            codepoint = first;
            length = 1;
        } else if ((first & 0xE0) == 0xC0) {
            codepoint = first & 0x1F;
            length = 2;
        } else if ((first & 0xF0) == 0xE0) {
            codepoint = first & 0x0F;
            length = 3;
        } else if ((first & 0xF8) == 0xF0) {
            codepoint = first & 0x07;
            length = 4;
        } else {
            output.push_back(U'\uFFFD');
            ++i;
            continue;
        }

        if (i + length > input.size()) {
            output.push_back(U'\uFFFD');
            ++i;
            continue;
        }

        bool valid = true;
        for (std::size_t offset = 1; offset < length; ++offset) {
            const auto continuation = static_cast<unsigned char>(input[i + offset]);
            if ((continuation & 0xC0) != 0x80) {
                valid = false;
                break;
            }
            codepoint = (codepoint << 6) | (continuation & 0x3F);
        }

        const bool overlong =
            (length == 2 && codepoint < 0x80) ||
            (length == 3 && codepoint < 0x800) ||
            (length == 4 && codepoint < 0x10000);
        const bool invalidScalar =
            codepoint > 0x10FFFF || (codepoint >= 0xD800 && codepoint <= 0xDFFF);
        if (!valid || overlong || invalidScalar) {
            output.push_back(U'\uFFFD');
            ++i;
            continue;
        }

        output.push_back(codepoint);
        i += length;
    }
    return output;
}

std::string trimLine(std::string value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) {
        return {};
    }
    const auto last = value.find_last_not_of(" \t\r\n");
    return value.substr(first, last - first + 1);
}

std::vector<std::u32string> splitTextLines(const std::string& contents) {
    std::vector<std::u32string> result;
    std::istringstream input(contents);
    std::string line;
    while (std::getline(input, line)) {
        line = trimLine(std::move(line));
        if (!line.empty()) {
            result.push_back(utf8ToUtf32(line));
        }
    }
    return result;
}

std::string asciiLower(std::string value) {
    std::transform(value.begin(), value.end(), value.begin(),
        [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    return value;
}

std::string htmlToPlainText(const std::string& html) {
    const std::string lowerHtml = asciiLower(html);
    std::string output;
    output.reserve(html.size());

    for (std::size_t i = 0; i < html.size();) {
        if (html[i] == '<') {
            const auto close = html.find('>', i + 1);
            if (close == std::string::npos) {
                output.push_back(html[i++]);
                continue;
            }

            const auto tag = asciiLower(trimLine(html.substr(i + 1, close - i - 1)));
            if (tag.rfind("style", 0) == 0 || tag.rfind("script", 0) == 0) {
                const std::string endTag = tag.rfind("style", 0) == 0
                    ? "</style" : "</script";
                const auto blockEnd = lowerHtml.find(endTag, close + 1);
                if (blockEnd == std::string::npos) {
                    break;
                }
                const auto blockClose = html.find('>', blockEnd);
                i = blockClose == std::string::npos ? html.size() : blockClose + 1;
                continue;
            }

            if (tag.rfind("br", 0) == 0 || tag.rfind("/p", 0) == 0 ||
                tag.rfind("/h", 0) == 0 || tag.rfind("/li", 0) == 0 ||
                tag.rfind("hr", 0) == 0) {
                output.push_back('\n');
            }
            i = close + 1;
            continue;
        }

        if (html[i] == '&') {
            const auto semicolon = html.find(';', i + 1);
            if (semicolon != std::string::npos && semicolon - i <= 10) {
                const auto entity = html.substr(i + 1, semicolon - i - 1);
                if (entity == "amp") output.push_back('&');
                else if (entity == "nbsp") output.push_back(' ');
                else if (entity == "quot") output.push_back('"');
                else if (entity == "apos" || entity == "#39") output.push_back('\'');
                else if (entity == "lt") output.push_back('<');
                else if (entity == "gt") output.push_back('>');
                else if (entity == "#10" || entity == "#xA" || entity == "#xa") output.push_back('\n');
                else output.append(html, i, semicolon - i + 1);
                i = semicolon + 1;
                continue;
            }
        }

        output.push_back(html[i++]);
    }
    return output;
}

std::optional<std::filesystem::path> findMusicFile(std::string_view theme) {
    std::vector<std::string> stems;
    if (theme == "Stage01") {
        stems = {"Stage01", "stage01", "BGM_Stage01", "bgm_stage01", "Stage_01", "stage_01", "BGM", "bgm"};
    } else {
        stems = {"Title", "title", "Menu", "menu", "BGM_Title", "bgm_title", "BGM", "bgm"};
    }

    static const std::array<std::string_view, 6> extensions{{
        ".ogg", ".mp3", ".flac", ".wav", ".aiff", ".aif"
    }};

    for (const auto& stem : stems) {
        for (const auto extension : extensions) {
            if (auto path = findResourceFile(stem + std::string(extension))) {
                return path;
            }
        }
    }
    return std::nullopt;
}

} // namespace

MenuAssets::~MenuAssets() {
    destroy();
}

std::size_t MenuAssets::load(SDL_Renderer* renderer) {
    if (!renderer) {
        return 0;
    }

    static const std::array<const char*, 9> filenames{{
        "Title_Background.png",
        "Title_Start_Normal.png",
        "Title_Start_Highlighted.png",
        "Title_Continue_Normal.png",
        "Title_Continue_Highlighted.png",
        "Title_Option_Normal.png",
        "Title_Option_Highlighted.png",
        "Title_About_Normal.png",
        "Title_About_Highlighted.png"
    }};

    destroy();
    for (const char* filename : filenames) {
        const auto path = findResourceFile(filename);
        if (!path) {
            continue;
        }

        SDL_Texture* texture = IMG_LoadTexture(renderer, path->string().c_str());
        if (!texture) {
            std::cerr << "PNG load failed for " << path->string()
                      << ": " << SDL_GetError() << "\n";
            continue;
        }
        SDL_SetTextureBlendMode(texture, SDL_BLENDMODE_BLEND);
        textures_.emplace(filename, texture);
        std::cout << "Loaded title image: " << path->string() << "\n";
    }
    return textures_.size();
}

SDL_Texture* MenuAssets::texture(std::string_view name) const noexcept {
    const auto found = textures_.find(std::string(name));
    return found == textures_.end() ? nullptr : found->second;
}

void MenuAssets::destroy() noexcept {
    for (auto& entry : textures_) {
        if (entry.second) {
            SDL_DestroyTexture(entry.second);
        }
    }
    textures_.clear();
}

MusicPlayer::~MusicPlayer() {
    shutdown();
}

void MusicPlayer::initialize() noexcept {
    if (!SDL_InitSubSystem(SDL_INIT_AUDIO)) {
        std::cerr << "Audio disabled: " << SDL_GetError() << "\n";
        return;
    }
    audioSubsystemInitialized_ = true;

    if (!MIX_Init()) {
        std::cerr << "SDL_mixer initialization failed: " << SDL_GetError() << "\n";
        return;
    }
    mixerInitialized_ = true;

    mixer_ = MIX_CreateMixerDevice(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, nullptr);
    if (!mixer_) {
        std::cerr << "Audio output unavailable: " << SDL_GetError() << "\n";
        return;
    }

    track_ = MIX_CreateTrack(mixer_);
    if (!track_) {
        std::cerr << "Music track creation failed: " << SDL_GetError() << "\n";
    }
}

void MusicPlayer::switchTheme(std::string_view theme) noexcept {
    if (theme == currentTheme_) {
        return;
    }
    currentTheme_.assign(theme);

    if (!mixer_ || !track_) {
        return;
    }

    const auto path = findMusicFile(theme);
    if (!path) {
        MIX_StopTrack(track_, 0);
        if (currentAudio_) {
            MIX_DestroyAudio(currentAudio_);
            currentAudio_ = nullptr;
        }
        std::cout << "No optional music file found for theme " << theme << "\n";
        return;
    }

    MIX_Audio* nextAudio = MIX_LoadAudio(mixer_, path->string().c_str(), false);
    if (!nextAudio) {
        std::cerr << "Music load failed for " << path->string()
                  << ": " << SDL_GetError() << "\n";
        MIX_StopTrack(track_, 0);
        if (currentAudio_) {
            MIX_DestroyAudio(currentAudio_);
            currentAudio_ = nullptr;
        }
        return;
    }

    MIX_StopTrack(track_, 0);
    if (!MIX_SetTrackAudio(track_, nextAudio)) {
        std::cerr << "Cannot assign music track: " << SDL_GetError() << "\n";
        MIX_DestroyAudio(nextAudio);
        return;
    }

    if (currentAudio_) {
        MIX_DestroyAudio(currentAudio_);
    }
    currentAudio_ = nextAudio;

    if (!MIX_PlayTrack(track_, 0)) {
        std::cerr << "Music playback failed: " << SDL_GetError() << "\n";
        return;
    }
    if (!MIX_SetTrackLoops(track_, -1)) {
        std::cerr << "Music loop setup failed: " << SDL_GetError() << "\n";
    }
    std::cout << "Playing " << theme << " music: " << path->string() << "\n";
}

void MusicPlayer::shutdown() noexcept {
    if (track_) {
        MIX_StopTrack(track_, 0);
        MIX_DestroyTrack(track_);
        track_ = nullptr;
    }
    if (currentAudio_) {
        MIX_DestroyAudio(currentAudio_);
        currentAudio_ = nullptr;
    }
    if (mixer_) {
        MIX_DestroyMixer(mixer_);
        mixer_ = nullptr;
    }
    if (mixerInitialized_) {
        MIX_Quit();
        mixerInitialized_ = false;
    }
    if (audioSubsystemInitialized_) {
        SDL_QuitSubSystem(SDL_INIT_AUDIO);
        audioSubsystemInitialized_ = false;
    }
    currentTheme_.clear();
}

std::vector<std::u32string> loadOpeningTextAsset() {
    const auto path = findResourceFile("Opening.txt");
    if (!path) {
        return {};
    }
    auto paragraphs = splitTextLines(readWholeFile(*path));
    if (paragraphs.empty()) {
        std::cerr << "Opening.txt was found but did not contain readable UTF-8 text.\n";
    }
    return paragraphs;
}

std::vector<std::u32string> loadAboutTextAsset() {
    if (const auto path = findResourceFile("About.html")) {
        const auto plainText = htmlToPlainText(readWholeFile(*path));
        auto paragraphs = splitTextLines(plainText);
        if (!paragraphs.empty()) {
            return paragraphs;
        }
        std::cerr << "About.html was found but did not contain readable text.\n";
    }

    // The fallback is the About.html excerpt supplied with the project handoff.
    static const std::array<std::string_view, 7> fallback{{
        "The War of Eustrath",
        "Ver. 1.2",
        "Developed by iQubi Inc.",
        "http://www.iqubi.com/",
        "Homepage : http://eustrath.iqubi.com/",
        "Follow Us : http://twitter.com/iqubi",
        "Support : eustrath@iqubi.com"
    }};

    std::vector<std::u32string> result;
    result.reserve(fallback.size());
    for (const auto line : fallback) {
        result.push_back(utf8ToUtf32(line));
    }
    return result;
}

} // namespace eustrath
