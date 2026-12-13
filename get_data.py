"""Download the public dataset used by this project (not stored in the repository).

carparts: monthly sales of car spare parts, from the R package expsmooth
by Rob J Hyndman (licence GPL-3).
"""
from pathlib import Path
from urllib.request import urlretrieve

URL = "https://raw.githubusercontent.com/robjhyndman/expsmooth/master/data/carparts.rda"
OUT = Path(__file__).parent / "data" / "carparts.rda"

if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    urlretrieve(URL, OUT)
    print("Saved", OUT)
