from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Profile:
    root: Path

    @property
    def data(self):
        return self.root / "data"

    @property
    def docs(self):
        return self.data / "docs"

    @property
    def index(self):
        return self.data / "index"

    @property
    def db(self):
        return self.data / "operations.sqlite3"


NOVAMARKET = Profile(Path(__file__).resolve().parent)
