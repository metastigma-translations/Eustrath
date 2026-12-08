# Media resource lookup — verified original bundle formats

## Result

The original ARMv7 Mach-O directly specifies two resource lookup conventions:

- Background music: `Music_<name>.m4a`
- Named sound effects: `<name>.wav`

These extensions are confirmed from the NSString arguments passed to `NSBundle.mainBundle pathForResource:ofType:` in the original executable. This is stronger evidence than a filename prefix or an assumption based on the iOS release date.

## Background-music call chain

1. `ScriptInterpreter.backgroundMusicCommand` (Thumb body `0x43b4`) obtains the header string through `getString` and sends it to `GameStage.setBackgroundMusic:`.
2. `GameStage.setBackgroundMusic:` (Thumb body `0x16c28`) stores the symbolic name in `SoundManager.setBgmName:` and starts `GameStage.playMusic`.
3. `GameStage.playMusic` (Thumb body `0x18350`) reads the stored BGM name and calls `SoundManager.playBgmNamed:`.
4. `SoundManager.playBgmNamed:` (Thumb body `0x1f410`) routes to `playMusicNamed:repeat:`.
5. `SoundManager.playMusicNamed:repeat:` (Thumb body `0x1f4dc`) prepends the exact constant `Music_` using `stringByAppendingString:`, then calls `NSBundle.mainBundle pathForResource:ofType:` with the exact extension constant `m4a`.
6. The returned path is converted using `NSURL.fileURLWithPath:` and passed to `AVAudioPlayer.initWithContentsOfURL:error:`; the resulting player is stored as the music player.

The two CFString records used by the method are:

| CFString object VA | String bytes | Length | Role |
|---:|---|---:|---|
| `0x74ee4` | `Music_` | 6 | Prefix concatenated before the scenario BGM name |
| `0x74ef4` | `m4a` | 3 | Resource type supplied to `pathForResource:ofType:` |

The supplied scenario corpus uses seven BGM symbols: `02`, `05`, `06`, `07`, `08`, `09`, and `10`. Their resolved bundle basenames are therefore `Music_02.m4a`, `Music_05.m4a`, `Music_06.m4a`, `Music_07.m4a`, `Music_08.m4a`, `Music_09.m4a`, and `Music_10.m4a`. The lookup convention is verified; the corresponding file payloads are absent from the supplied archive.

## Named sound-effect call chain

1. `SoundManager.playSoundNamed:` (Thumb body `0x1f718`) requests the named sound through `cachedSoundDataNamed:` and sends the returned data to `playSoundData:`.
2. `SoundManager.cachedSoundDataNamed:` (Thumb body `0x1fa68`) checks the in-memory cache and, on a cache miss, calls `soundDataNamed:` before storing the data.
3. `SoundManager.soundDataNamed:` (Thumb body `0x1f870`) calls `NSBundle.mainBundle pathForResource:ofType:` with the supplied sound name and the exact type constant `wav`, then loads the returned file through `NSData.dataWithContentsOfFile:`.

The six distinct `#playsound` names observed in the original scenario corpus therefore resolve through the named-sound path as:

| Scenario sound name | Bundle filename |
|---|---|
| `Tianerx_Init` | `Tianerx_Init.wav` |
| `Tianerx_Appear` | `Tianerx_Appear.wav` |
| `Tianerx_Bump` | `Tianerx_Bump.wav` |
| `Scream` | `Scream.wav` |
| `Explode` | `Explode.wav` |
| `Shoot` | `Shoot.wav` |

The integer-indexed `playSound:` methods use a separate native sound table and are not conflated with the six named `#playsound` resources.

## What is and is not established

**Established:** the bundle lookup basenames/extensions above; the music player is constructed from a file URL with `AVAudioPlayer`; named SFX bytes are loaded into `NSData` and pass through the sound-data player path; and the six symbolic `#playsound` names.

**Not established:** the actual media bytes, M4A codec (AAC, ALAC, or another supported payload), WAV sample encoding/bit depth/channel count/sample rate, loop metadata encoded in the files, or platform decoder compatibility. An `.m4a` extension establishes the bundle resource type requested by the program, not the codec inside that file. Do not select or transcode substitute files based only on the extension.

The original `Eustrath HD.7z` archive and the recovered 260-name resource inventory contain no audio payload files. The audio filename convention can be implemented exactly, but successful playback cannot be validated until authorized original/replacement media with matching names is available.

## Reproducible binary evidence

Original executable: `Eustrath HD`, ARMv7 Mach-O, SHA-256 `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`.

| Method | Thumb body | Relevant native evidence |
|---|---:|---|
| `ScriptInterpreter.backgroundMusicCommand` | `0x43b4` | Reads BGM header string and sends `setBackgroundMusic:` |
| `GameStage.setBackgroundMusic:` | `0x16c28` | Stores BGM name and starts music |
| `GameStage.playMusic` | `0x18350` | Sends `playBgmNamed:` using stored BGM name |
| `SoundManager.playBgmNamed:` | `0x1f410` | Delegates to `playMusicNamed:repeat:` |
| `SoundManager.playMusicNamed:repeat:` | `0x1f4dc` | `Music_` + name, `ofType:@"m4a"`, AVAudioPlayer URL initializer |
| `SoundManager.playSoundNamed:` | `0x1f718` | Named SFX cache → sound-data playback |
| `SoundManager.soundDataNamed:` | `0x1f870` | `ofType:@"wav"`, NSData file load |
| `SoundManager.cachedSoundDataNamed:` | `0x1fa68` | Cache lookup and miss fallback to `soundDataNamed:` |

See [ASSET_REFERENCE_INDEX.md](ASSET_REFERENCE_INDEX.md) for all 260 recovered resource-name entries and the NIB image-reference subsets.