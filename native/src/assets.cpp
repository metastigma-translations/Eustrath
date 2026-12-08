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
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>
#include <cstring>
#include <cstdint>
#include <limits>
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <wrl/client.h>
#elif defined(__linux__)
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/channel_layout.h>
#include <libavutil/error.h>
#include <libavutil/mathematics.h>
#include <libavutil/samplefmt.h>
#include <libswresample/swresample.h>
}
#else
#error "Original Eustrath M4A playback is implemented for Windows and Linux"
#endif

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
    static const std::array<std::string_view, 31> folders{{
        "", "Resources", "resources", "Assets", "assets", "Data", "data",
        "GameData", "GameData/Resources", "GameData/Assets",
        "Textures", "textures", "Texture", "texture",
        "Images", "images", "UI", "ui",
        "GameData/Textures", "GameData/textures", "GameData/Texture",
        "GameData/Images", "GameData/images", "GameData/UI", "GameData/ui",
        "Music", "music", "BGM", "bgm", "Audio", "audio"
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


constexpr int kMusicSampleRate = 44100;
constexpr int kMusicChannels = 2;
constexpr int kMusicBytesPerFrame = 4;

bool isSafeBgmIdentifier(std::string_view name) noexcept {
    if (name.empty()) return false;
    for (const unsigned char ch : name) {
        if (!((ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') ||
              (ch >= 'a' && ch <= 'z') || ch == '_' || ch == '-')) return false;
    }
    return true;
}

bool decodeOriginalM4a(
    const std::filesystem::path& path,
    std::vector<std::uint8_t>& pcm,
    std::string& error) noexcept {
    pcm.clear();
    error.clear();
    try {
#if defined(_WIN32)
        using Microsoft::WRL::ComPtr;
        struct MFSession {
            bool comInitialized = false;
            bool mfStarted = false;
            ~MFSession() {
                if (mfStarted) MFShutdown();
                if (comInitialized) CoUninitialize();
            }
        } session;
        const HRESULT coResult = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (SUCCEEDED(coResult)) session.comInitialized = true;
        else if (coResult != RPC_E_CHANGED_MODE) {
            error = "CoInitializeEx failed (HRESULT " + std::to_string(static_cast<unsigned long>(coResult)) + ")";
            return false;
        }
        HRESULT hr = MFStartup(MF_VERSION, MFSTARTUP_FULL);
        if (FAILED(hr)) {
            error = "MFStartup failed (HRESULT " + std::to_string(static_cast<unsigned long>(hr)) + ")";
            return false;
        }
        session.mfStarted = true;
        const std::string utf8Path = path.u8string();
        if (utf8Path.size() > static_cast<std::size_t>(std::numeric_limits<int>::max())) {
            error = "M4A path is too long"; return false;
        }
        const int chars = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
            utf8Path.data(), static_cast<int>(utf8Path.size()), nullptr, 0);
        if (chars <= 0) { error = "cannot convert M4A path from UTF-8"; return false; }
        std::wstring widePath(static_cast<std::size_t>(chars), L'\0');
        if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8Path.data(),
            static_cast<int>(utf8Path.size()), widePath.data(), chars) != chars) {
            error = "cannot convert M4A path to UTF-16"; return false;
        }
        ComPtr<IMFSourceReader> reader;
        hr = MFCreateSourceReaderFromURL(widePath.c_str(), nullptr, reader.GetAddressOf());
        if (FAILED(hr)) {
            error = "Media Foundation cannot open " + utf8Path +
                " (HRESULT " + std::to_string(static_cast<unsigned long>(hr)) + ")";
            return false;
        }
        hr = reader->SetStreamSelection(MF_SOURCE_READER_ALL_STREAMS, FALSE);
        if (SUCCEEDED(hr)) hr = reader->SetStreamSelection(MF_SOURCE_READER_FIRST_AUDIO_STREAM, TRUE);
        if (FAILED(hr)) { error = "Media Foundation cannot select M4A audio stream"; return false; }

        ComPtr<IMFMediaType> type;
        hr = MFCreateMediaType(type.GetAddressOf());
        if (SUCCEEDED(hr)) hr = type->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Audio);
        if (SUCCEEDED(hr)) hr = type->SetGUID(MF_MT_SUBTYPE, MFAudioFormat_PCM);
        if (SUCCEEDED(hr)) hr = type->SetUINT32(MF_MT_AUDIO_NUM_CHANNELS, kMusicChannels);
        if (SUCCEEDED(hr)) hr = type->SetUINT32(MF_MT_AUDIO_SAMPLES_PER_SECOND, kMusicSampleRate);
        if (SUCCEEDED(hr)) hr = type->SetUINT32(MF_MT_AUDIO_BITS_PER_SAMPLE, 16);
        if (SUCCEEDED(hr)) hr = type->SetUINT32(MF_MT_AUDIO_BLOCK_ALIGNMENT, kMusicBytesPerFrame);
        if (SUCCEEDED(hr)) hr = type->SetUINT32(MF_MT_AUDIO_AVG_BYTES_PER_SECOND, kMusicSampleRate*kMusicBytesPerFrame);
        if (SUCCEEDED(hr)) hr = reader->SetCurrentMediaType(MF_SOURCE_READER_FIRST_AUDIO_STREAM,nullptr,type.Get());
        if (FAILED(hr)) { error = "Media Foundation cannot negotiate 44.1 kHz stereo PCM"; return false; }

        for (;;) {
            DWORD streamIndex=0, flags=0; LONGLONG timestamp=0;
            ComPtr<IMFSample> sample;
            hr=reader->ReadSample(MF_SOURCE_READER_FIRST_AUDIO_STREAM,0,&streamIndex,&flags,&timestamp,sample.GetAddressOf());
            if (FAILED(hr)) { error="Media Foundation failed while decoding M4A"; return false; }
            if (sample) {
                ComPtr<IMFMediaBuffer> buffer;
                hr=sample->ConvertToContiguousBuffer(buffer.GetAddressOf());
                if (FAILED(hr)) { error="Media Foundation cannot access decoded PCM"; return false; }
                BYTE* data=nullptr; DWORD maxLength=0, currentLength=0;
                hr=buffer->Lock(&data,&maxLength,&currentLength);
                if (FAILED(hr)) { error="Media Foundation cannot lock decoded PCM"; return false; }
                try { pcm.insert(pcm.end(),data,data+currentLength); }
                catch (...) { buffer->Unlock(); throw; }
                buffer->Unlock();
            }
            if ((flags & MF_SOURCE_READERF_ENDOFSTREAM)!=0) break;
        }
        if (pcm.empty() || pcm.size()%kMusicBytesPerFrame!=0) {
            error="M4A decoder returned no complete stereo PCM frames"; pcm.clear(); return false;
        }
        return true;
#elif defined(__linux__)
        struct FFmpegState {
            AVFormatContext* format=nullptr; AVCodecContext* decoder=nullptr;
            AVPacket* packet=nullptr; AVFrame* frame=nullptr; SwrContext* swr=nullptr;
            ~FFmpegState() {
                swr_free(&swr); av_frame_free(&frame); av_packet_free(&packet);
                avcodec_free_context(&decoder); if(format) avformat_close_input(&format);
            }
        } state;
        auto fferr=[](int code) {
            char buffer[AV_ERROR_MAX_STRING_SIZE]{}; av_strerror(code,buffer,sizeof(buffer));
            return std::string(buffer);
        };
        const std::string filename=path.string();
        int rc=avformat_open_input(&state.format,filename.c_str(),nullptr,nullptr);
        if(rc<0) { error="FFmpeg cannot open "+filename+": "+fferr(rc); return false; }
        rc=avformat_find_stream_info(state.format,nullptr);
        if(rc<0) { error="FFmpeg cannot read M4A stream information: "+fferr(rc); return false; }
        const AVCodec* codec=nullptr;
        const int audioStream=av_find_best_stream(state.format,AVMEDIA_TYPE_AUDIO,-1,-1,&codec,0);
        if(audioStream<0 || !codec) { error="M4A has no decodable audio stream"; return false; }
        state.decoder=avcodec_alloc_context3(codec);
        if(!state.decoder) { error="FFmpeg cannot allocate AAC decoder context"; return false; }
        rc=avcodec_parameters_to_context(state.decoder,state.format->streams[audioStream]->codecpar);
        if(rc<0) { error="FFmpeg cannot read AAC stream parameters: "+fferr(rc); return false; }
        rc=avcodec_open2(state.decoder,codec,nullptr);
        if(rc<0) { error="FFmpeg cannot initialise AAC decoder: "+fferr(rc); return false; }
        if(state.decoder->sample_rate<=0 || state.decoder->ch_layout.nb_channels<=0) {
            error="AAC stream has invalid sample-rate/channel metadata"; return false;
        }
        AVChannelLayout inputLayout{},outputLayout{};
        if(av_channel_layout_copy(&inputLayout,&state.decoder->ch_layout)<0) {
            error="FFmpeg cannot copy AAC channel layout"; return false;
        }
        av_channel_layout_default(&outputLayout,kMusicChannels);
        rc=swr_alloc_set_opts2(&state.swr,&outputLayout,AV_SAMPLE_FMT_S16,kMusicSampleRate,
            &inputLayout,state.decoder->sample_fmt,state.decoder->sample_rate,0,nullptr);
        av_channel_layout_uninit(&inputLayout); av_channel_layout_uninit(&outputLayout);
        if(rc<0 || !state.swr) { error="FFmpeg cannot create M4A PCM resampler"; return false; }
        rc=swr_init(state.swr);
        if(rc<0) { error="FFmpeg cannot initialise M4A resampler: "+fferr(rc); return false; }
        state.packet=av_packet_alloc(); state.frame=av_frame_alloc();
        if(!state.packet || !state.frame) { error="FFmpeg cannot allocate decode buffers"; return false; }

        auto convertFrame=[&]() -> bool {
            const auto delay=swr_get_delay(state.swr,state.decoder->sample_rate);
            const auto capacity64=av_rescale_rnd(delay+state.frame->nb_samples,kMusicSampleRate,
                state.decoder->sample_rate,AV_ROUND_UP);
            if(capacity64<=0) return true;
            if(capacity64>std::numeric_limits<int>::max()/kMusicBytesPerFrame) {
                error="decoded M4A frame too large"; return false;
            }
            const int capacity=static_cast<int>(capacity64);
            std::vector<std::uint8_t> converted(static_cast<std::size_t>(capacity)*kMusicBytesPerFrame);
            std::uint8_t* outPlanes[]={converted.data()};
            rc=swr_convert(state.swr,outPlanes,capacity,
                const_cast<const std::uint8_t**>(state.frame->extended_data),state.frame->nb_samples);
            if(rc<0) { error="FFmpeg resample error: "+fferr(rc); return false; }
            const auto bytes=static_cast<std::size_t>(rc)*kMusicBytesPerFrame;
            pcm.insert(pcm.end(),converted.begin(),converted.begin()+bytes);
            return true;
        };
        auto receiveFrames=[&]() -> bool {
            for(;;) {
                rc=avcodec_receive_frame(state.decoder,state.frame);
                if(rc==AVERROR(EAGAIN)||rc==AVERROR_EOF) return true;
                if(rc<0) { error="AAC decode error: "+fferr(rc); return false; }
                const bool ok=convertFrame(); av_frame_unref(state.frame);
                if(!ok) return false;
            }
        };
        while((rc=av_read_frame(state.format,state.packet))>=0) {
            if(state.packet->stream_index==audioStream) {
                rc=avcodec_send_packet(state.decoder,state.packet);
                if(rc<0) { av_packet_unref(state.packet); error="AAC packet rejected: "+fferr(rc); return false; }
                if(!receiveFrames()) { av_packet_unref(state.packet); return false; }
            }
            av_packet_unref(state.packet);
        }
        if(rc!=AVERROR_EOF) { error="M4A read failed: "+fferr(rc); return false; }
        rc=avcodec_send_packet(state.decoder,nullptr);
        if(rc<0 && rc!=AVERROR_EOF) { error="AAC decoder flush failed: "+fferr(rc); return false; }
        if(!receiveFrames()) return false;
        for(;;) {
            const auto delay=swr_get_delay(state.swr,state.decoder->sample_rate);
            const auto capacity64=av_rescale_rnd(delay,kMusicSampleRate,state.decoder->sample_rate,AV_ROUND_UP);
            if(capacity64<=0) break;
            if(capacity64>std::numeric_limits<int>::max()/kMusicBytesPerFrame) {
                error="M4A resampler tail too large"; return false;
            }
            const int capacity=static_cast<int>(capacity64);
            std::vector<std::uint8_t> converted(static_cast<std::size_t>(capacity)*kMusicBytesPerFrame);
            std::uint8_t* outPlanes[]={converted.data()};
            rc=swr_convert(state.swr,outPlanes,capacity,nullptr,0);
            if(rc<0) { error="M4A resampler flush failed: "+fferr(rc); return false; }
            if(rc==0) break;
            const auto bytes=static_cast<std::size_t>(rc)*kMusicBytesPerFrame;
            pcm.insert(pcm.end(),converted.begin(),converted.begin()+bytes);
        }
        if(pcm.empty() || pcm.size()%kMusicBytesPerFrame!=0) {
            error="FFmpeg returned no complete stereo PCM frames"; pcm.clear(); return false;
        }
        return true;
#endif
    } catch(const std::exception& e) { error=e.what(); pcm.clear(); return false; }
    catch(...) { error="unknown M4A decoder failure"; pcm.clear(); return false; }
}

} // namespace

MenuAssets::~MenuAssets() {
    destroy();
}

std::size_t MenuAssets::load(SDL_Renderer* renderer) {
    if (!renderer) {
        throw std::invalid_argument("MenuAssets::load requires a Vulkan renderer");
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
    std::vector<std::string> failures;
    for (const char* filename : filenames) {
        const auto path = findResourceFile(filename);
        if (!path) {
            failures.emplace_back(std::string(filename) + " (not found in the resource directories)");
            continue;
        }

        SDL_Texture* texture = IMG_LoadTexture(renderer, path->string().c_str());
        if (!texture) {
            failures.emplace_back(path->string() + " (PNG load failed: " + SDL_GetError() + ")");
            continue;
        }
        SDL_SetTextureBlendMode(texture, SDL_BLENDMODE_BLEND);
        textures_.emplace(filename, texture);
        std::cout << "Loaded title image: " << path->string() << "\n";
    }

    if (!failures.empty()) {
        destroy();
        std::ostringstream message;
        message << "Required title-screen textures are missing or unreadable:";
        for (const auto& failure : failures) {
            message << "\n  - " << failure;
        }
        throw std::runtime_error(message.str());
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

MusicPlayer::~MusicPlayer() { shutdown(); }

void MusicPlayer::initialize() noexcept {
    if(!SDL_InitSubSystem(SDL_INIT_AUDIO)) {
        std::cerr<<"Audio disabled: "<<SDL_GetError()<<"\n"; return;
    }
    audioSubsystemInitialized_=true;
    SDL_AudioSpec spec{};
    spec.format=SDL_AUDIO_S16; spec.channels=kMusicChannels; spec.freq=kMusicSampleRate;
    stream_=SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,&spec,
        &MusicPlayer::provideAudio,this);
    if(!stream_) { std::cerr<<"Audio output unavailable: "<<SDL_GetError()<<"\n"; return; }
    if(!SDL_ResumeAudioStreamDevice(stream_))
        std::cerr<<"Cannot start audio output: "<<SDL_GetError()<<"\n";
}

void SDLCALL MusicPlayer::provideAudio(
    void* userdata,SDL_AudioStream* stream,int additionalAmount,int totalAmount) {
    (void)totalAmount;
    auto* player=static_cast<MusicPlayer*>(userdata);
    if(!player||additionalAmount<=0) return;
    try {
        std::vector<std::uint8_t> chunk(static_cast<std::size_t>(additionalAmount),0);
        if(!player->pcm_.empty()) {
            std::size_t written=0;
            while(written<chunk.size()) {
                const std::size_t available=player->pcm_.size()-player->pcmOffset_;
                const std::size_t count=std::min(available,chunk.size()-written);
                std::memcpy(chunk.data()+written,player->pcm_.data()+player->pcmOffset_,count);
                written+=count; player->pcmOffset_+=count;
                if(player->pcmOffset_>=player->pcm_.size()) player->pcmOffset_=0;
            }
        }
        if(!SDL_PutAudioStreamData(stream,chunk.data(),additionalAmount))
            SDL_Log("M4A callback could not submit PCM: %s",SDL_GetError());
    } catch(...) { SDL_Log("M4A callback could not allocate PCM buffer"); }
}

void MusicPlayer::stop() noexcept {
    currentBgmId_.clear();
    if(!stream_) { pcm_.clear(); pcmOffset_=0; return; }
    SDL_PauseAudioStreamDevice(stream_);
    if(SDL_LockAudioStream(stream_)) {
        pcm_.clear(); pcmOffset_=0; SDL_ClearAudioStream(stream_);
        SDL_UnlockAudioStream(stream_);
    }
}

void MusicPlayer::playBgmName(std::string_view name) noexcept {
    if(name.empty()) { stop(); return; }
    if(name==currentBgmId_) return;
    if(!isSafeBgmIdentifier(name)) {
        std::cerr<<"Refusing invalid scenario #bgm identifier\n"; stop(); return;
    }
    if(!stream_) return;
    const std::string resourceName="Music_"+std::string(name)+".m4a";
    const auto path=findResourceFile(resourceName);
    if(!path) {
        std::cerr<<"Original BGM resource not found: "<<resourceName<<"\n"; stop(); return;
    }
    std::vector<std::uint8_t> decoded;
    std::string error;
    if(!decodeOriginalM4a(*path,decoded,error)) {
        std::cerr<<"Cannot decode original BGM "<<path->string()<<": "<<error<<"\n";
        stop(); return;
    }
    SDL_PauseAudioStreamDevice(stream_);
    if(!SDL_LockAudioStream(stream_)) {
        std::cerr<<"Cannot lock audio stream: "<<SDL_GetError()<<"\n"; return;
    }
    pcm_.swap(decoded); pcmOffset_=0; SDL_ClearAudioStream(stream_);
    currentBgmId_.assign(name);
    SDL_UnlockAudioStream(stream_);
    if(!SDL_ResumeAudioStreamDevice(stream_))
        std::cerr<<"Cannot resume original BGM: "<<SDL_GetError()<<"\n";
    else
        std::cout<<"Playing original BGM "<<resourceName<<" ("<<pcm_.size()<<" PCM bytes)\n";
}

void MusicPlayer::shutdown() noexcept {
    stop();
    if(stream_) { SDL_DestroyAudioStream(stream_); stream_=nullptr; }
    if(audioSubsystemInitialized_) {
        SDL_QuitSubSystem(SDL_INIT_AUDIO); audioSubsystemInitialized_=false;
    }
    pcm_.clear(); pcmOffset_=0;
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
