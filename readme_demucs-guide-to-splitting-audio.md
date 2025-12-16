# Demucs - Audio Stem Separation Guide

## Installation

```powershell
pip install demucs
pip install torchcodec  # Required for saving output files
```

## Basic Usage

### Simple Separation (4 stems: vocals, drums, bass, other)
```powershell
demucs "path\to\your\song.wav"
```

### Specify Output Location
```powershell
demucs "path\to\song.wav" -o "E:\media\stem splits\output"
```

### Use MP3 Output (smaller files)
```powershell
demucs "path\to\song.wav" --mp3
```

### Use FLAC Output (lossless, smaller than WAV)
```powershell
demucs "path\to\song.wav" --flac
```

## Models

### Default Model (htdemucs - Hybrid Transformer)
```powershell
demucs "song.wav"
```
- Latest model, usually best quality
- Sometimes performs worse on certain tracks

### MDX Extra Quality (often better results)
```powershell
demucs -n mdx_extra_q "song.wav"
```
- Previous default model
- Try this if htdemucs results aren't good

### 6-Stem Model (includes piano and guitar)
```powershell
demucs -n htdemucs_6s "song.wav"
```
- Separates: vocals, drums, bass, other, piano, guitar

### All Available Models
- `htdemucs` - Latest hybrid transformer (default)
- `htdemucs_ft` - Fine-tuned version
- `htdemucs_6s` - 6-stem version
- `mdx_extra` - MDX model
- `mdx_extra_q` - MDX extra quality (recommended alternative)

## Common Options

### Process Multiple Files
```powershell
demucs "song1.wav" "song2.wav" "song3.wav"
```

### Two Stems Only (vocals and accompaniment)
```powershell
demucs --two-stems=vocals "song.wav"
```

### Specify Device (GPU vs CPU)
```powershell
demucs --device cuda "song.wav"  # Use GPU
demucs --device cpu "song.wav"   # Use CPU only
```

### Adjust Quality vs Speed
```powershell
demucs --shifts 1 "song.wav"     # Faster, lower quality
demucs --shifts 10 "song.wav"    # Slower, higher quality (default is 1)
```

## Output Location

By default, separated tracks are saved to:
```
C:\Users\YourUsername\separated\[model_name]\[song_name]\
```

Each stem will be saved as:
- `vocals.wav`
- `drums.wav`
- `bass.wav`
- `other.wav`

(Or `piano.wav` and `guitar.wav` with 6-stem model)

## Troubleshooting

### ImportError: TorchCodec Required
```powershell
pip install torchcodec
```

### If TorchCodec Install Fails
```powershell
pip install torchaudio==2.1.0
```
Or use `--mp3` flag to bypass the issue.

### Out of Memory (GPU)
```powershell
demucs --device cpu "song.wav"  # Force CPU usage
```

### Slow Processing
- GPU processing is much faster if you have a compatible NVIDIA GPU
- Use `--shifts 1` for faster (but lower quality) processing

## Tips for Music Production

### Study Professional Tracks
Separate commercial tracks to see how they're mixed and arranged:
```powershell
demucs -n htdemucs_6s "reference_track.wav" --flac
```

### Extract Drums for Sampling
```powershell
demucs --two-stems=drums "song.wav"
```

### Remove Vocals for Remixing
```powershell
demucs --two-stems=vocals "song.wav"
# Then use the "no_vocals.wav" file
```

### Batch Process Your Library
```powershell
demucs "E:\music\*.wav" -o "E:\stems" --mp3
```

## Quality Comparison

If unsure which model to use, try both:
```powershell
demucs -n htdemucs "song.wav" -o "E:\test\htdemucs"
demucs -n mdx_extra_q "song.wav" -o "E:\test\mdx_extra_q"
```

Then compare the results and use whichever sounds better.

## Integration with Ultimate Vocal Remover

UVR actually includes Demucs models in its interface. You can use either:
- **UVR GUI** - Easier, visual interface
- **Demucs CLI** - Faster for batch processing, scriptable

Both use the same underlying models.

## Examples

demucs -n mdx_extra_q "E:\media\stem splits\1_Prince - Controversy_(Instrumental).wav" -o "E:\media\stem splits" --flac
demucs -n htdemucs_6s "E:\media\stem splits\1_Prince - Controversy_(Instrumental).wav" -o "E:\media\stem splits" --mp3-preset 2
