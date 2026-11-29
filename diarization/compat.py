"""Compatibilité torchaudio pour pyannote.audio 3.x.

pyannote.audio 3.x s'appuie sur l'API d'entrées/sorties de torchaudio (AudioMetaData,
list_audio_backends, info). torchaudio 2.9+ a retiré ces éléments ; or la seule roue CPU aarch64
disponible avec torch 2.10 est torchaudio 2.10. Sur amd64 (torch 2.6 / torchaudio 2.6) ces
attributs existent : rien n'est alors remplacé.

Le service ne lit jamais de fichier par chemin : la forme d'onde arrive en mémoire, décodée par
soundfile. Les remplacements ci-dessous ne servent donc qu'à l'import de pyannote ; toute tentative
de lecture par chemin échoue explicitement.
"""

from dataclasses import dataclass

import torchaudio


if not hasattr(torchaudio, "AudioMetaData"):

    @dataclass
    class AudioMetaData:
        sample_rate: int = 0
        num_frames: int = 0
        num_channels: int = 0
        bits_per_sample: int = 0
        encoding: str = ""

    torchaudio.AudioMetaData = AudioMetaData

if not hasattr(torchaudio, "list_audio_backends"):

    def list_audio_backends():
        # pyannote choisit « soundfile » (le décodeur réellement utilisé par le service)
        return ["soundfile"]

    torchaudio.list_audio_backends = list_audio_backends

if not hasattr(torchaudio, "info"):

    def info(*args, **kwargs):
        raise NotImplementedError("lecture par chemin de fichier non prise en charge : fournir la forme d'onde")

    torchaudio.info = info
