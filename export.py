"""Generate the browser snapshot using the real pipeline."""
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pulse import connect, digest, ingest, stream


def snapshot(path):
    runs = []
    for _ in range(2):
        db = connect(path)
        source = stream(50000)
        sent = 0
        while batch := list(itertools.islice(source, 256)):
            ingest(db, batch)
            sent += len(batch)
        unique, late = db.execute('SELECT count(*),sum(late) FROM events').fetchone()
        windows = db.execute('''SELECT machine,start,samples,round(total/samples,2),spikes
                                FROM windows ORDER BY machine,start''').fetchall()
        runs.append(dict(sent=sent, unique=unique, late=late, digest=digest(db)))
        db.close()
    if runs[0] != runs[1] or unique != late + sum(row[2] for row in windows):
        raise RuntimeError('Replay or conservation check failed')
    return dict(runs=runs, windows=windows)


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        data = snapshot(Path(folder) / 'snapshot.db')
        Path(__file__).with_name('docs').joinpath('snapshot.json').write_text(
            json.dumps(data) + '\n', encoding='utf-8')
