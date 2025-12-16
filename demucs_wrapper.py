"""
Wrapper script for demucs that disables torchcodec.
This script patches torchaudio to use soundfile directly.
"""
import sys
import os

# Block torchcodec from being imported by replacing it in sys.modules
class FakeTorchCodec:
    """Fake module that raises ImportError when accessed."""
    def __getattr__(self, name):
        raise ImportError("torchcodec is disabled")

# Install the fake module before any imports
sys.modules['torchcodec'] = FakeTorchCodec()
sys.modules['torchcodec.encoders'] = FakeTorchCodec()

# Force environment variables
os.environ['TORCHAUDIO_USE_BACKEND_DISPATCHER'] = '0'
os.environ['TORCHAUDIO_BACKEND'] = 'soundfile'

# Import torchaudio and patch its save function
import torchaudio
import soundfile as sf
import torch

# Replace torchaudio.save with direct soundfile implementation
original_save = torchaudio.save

def patched_save(filepath, src, sample_rate, channels_first=True, encoding=None, bits_per_sample=None, **kwargs):
    """Patched save function that uses soundfile directly."""
    # Convert torch tensor to numpy
    if isinstance(src, torch.Tensor):
        audio = src.cpu().numpy()
    else:
        audio = src

    # Handle channels_first format (default for torchaudio)
    if channels_first and audio.ndim > 1:
        audio = audio.T  # Transpose to channels_last for soundfile

    # Map encoding if provided
    subtype = None
    if encoding:
        encoding_map = {
            'PCM_S': 'PCM_16',
            'PCM_U': 'PCM_16',
            'PCM_F': 'FLOAT',
        }
        subtype = encoding_map.get(encoding, 'PCM_16')
    elif bits_per_sample:
        subtype = f'PCM_{bits_per_sample}'

    # Save using soundfile
    sf.write(filepath, audio, sample_rate, subtype=subtype)

torchaudio.save = patched_save

# Now import and run demucs
from demucs.separate import main
if __name__ == '__main__':
    sys.exit(main())
