"""Az epizód feliratos feltöltése elsőbbséget kap a régi változattal szemben."""

from pathlib import Path


def episode_upload_receipt(episode, directory):
    directory = Path(directory).expanduser()
    burned = directory / f'Daha17_{episode}_1080p.hu.videa.json'
    if burned.exists():
        return burned
    return directory / f'Daha17_{episode}_1080p.videa.json'
