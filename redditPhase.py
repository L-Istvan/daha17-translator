"""A külön reddit-poster csomag meghívása a kiválasztott epizóddal."""

import json
import os
from pathlib import Path
import re
from uploadReceipt import episode_upload_receipt


def publish_episode(*, episode, directory='.', headless=None):
    # Az epizód saját bizonylatát használjuk, nem a legutóbbi másik rész linkjét.
    state = json.loads(episode_upload_receipt(episode, directory).read_text(encoding='utf-8'))
    vcode = state.get('vcode', '')
    if state.get('status') != 'complete' or not isinstance(vcode, str) or not re.fullmatch(r'[A-Za-z0-9]{16}', vcode):
        raise ValueError('Nincs érvényes Videa-feltöltési mentés a Reddit-poszthoz.')
    subreddit = os.getenv('REDDIT_SUBREDDIT', '').strip()
    if not subreddit:
        raise ValueError('A Reddit-posztoláshoz állítsd be: REDDIT_SUBREDDIT.')
    from reddit_poster import post_text

    return post_text(
        title=f'Daha 17 – {episode}. rész magyar felirattal',
        text=(f'Elkészült a Daha 17 {episode}. részének magyar felirata.\n\n'
              f'Megtekintés: https://videa.hu/player?v={vcode}'),
        subreddit=subreddit,
        state_dir=Path(os.environ['REDDIT_STATE_DIR']).expanduser() if os.getenv('REDDIT_STATE_DIR')
                  else Path(directory).expanduser().resolve() / 'reddit-state',
        headless=(os.getenv('REDDIT_HEADLESS', 'true').strip().lower() not in ('false', '0', 'no')
                  if headless is None else headless),
    )
