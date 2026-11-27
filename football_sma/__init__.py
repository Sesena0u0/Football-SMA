"""Football multi-agent — Master 2 Systèmes Multi-Agents (ESMIA Innovation).

Un seul prototype de football qui évolue du TP0 (agent réactif) au TP6
(architecture hybride réactif + BDI + planification + communication + Q-learning).
"""

from .config import MODES, SimConfig

__all__ = ["SimConfig", "MODES"]
__version__ = "1.0.0"
