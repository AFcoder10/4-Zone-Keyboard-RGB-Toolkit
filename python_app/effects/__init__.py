# Effect registry for dynamic loading
EFFECT_REGISTRY = {}

def register_effect(name: str, effect_class: type):
    EFFECT_REGISTRY[name] = effect_class

def get_effect(name: str) -> type:
    return EFFECT_REGISTRY.get(name)

def list_effects() -> list:
    return list(EFFECT_REGISTRY.keys())

# Auto-import all effects so they self-register on import
from effects.reactive_typing import ReactiveTypingEffect  # noqa: F401
from effects.smooth_wave import SmoothWaveEffect  # noqa: F401
from effects.lightning import LightningEffect  # noqa: F401
from effects.scanner import ScannerEffect  # noqa: F401
from effects.party import PartyEffect  # noqa: F401
from effects.realistic_fire import RealisticFireEffect  # noqa: F401
from effects.aurora import AuroraEffect  # noqa: F401
from effects.meteor import MeteorEffect  # noqa: F401
from effects.mouse_aura import MouseAuraEffect  # noqa: F401
from effects.battery import BatteryEffect  # noqa: F401
from effects.temperature import TemperatureEffect  # noqa: F401
from effects.ambient import AmbientEffect  # noqa: F401
from effects.audio_visualizer import AudioVisualizerEffect  # noqa: F401
from effects.christmas import ChristmasLightsEffect  # noqa: F401
from effects.custom_sequence import CustomSequenceEffect  # noqa: F401
