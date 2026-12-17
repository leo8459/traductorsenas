"""Motor local de Lengua de Señas Boliviana."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "A B C D E F G H I J K L LL M N Ñ O P Q R S T U V W X Y Z".split()
NUMBERS = [str(n) for n in range(11)]
LABELS = set(LETTERS + NUMBERS)
MOTION = {"LL": 0, "J": 20, "Ñ": 12, "Z": 8, "10": 4}
STATIC = LABELS - MOTION.keys()
